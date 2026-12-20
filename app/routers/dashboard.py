"""Resumo do dashboard, calculado com agregações SQL.

Regras do MVP para autônomos/MEI:
- Totais realizados (receitas, despesas, saldos e despesas por
  categoria) consideram apenas transações pagas (status="paid").
- Transações pendentes aparecem nos totais "a receber" (receitas
  pendentes) e "a pagar" (despesas pendentes), somando todas as
  pendências em aberto, não só as do mês selecionado.
- Alertas listam contas pendentes com vencimento (due_date) já
  vencido ou vencendo nos próximos 7 dias — incluindo o DAS, quando
  cadastrado como despesa pendente na categoria "imposto/das".
- O filtro opcional `scope` (business/personal) vale para tudo.
"""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mei import (
    MeiActivity,
    alert_level,
    ceiling_limit,
    das_components,
    next_das_due,
    safe_pro_labore,
)
from app.models import Transaction, User
from app.routers.transactions import MONTH_PATTERN, parse_month
from app.schemas import (
    CashFlowMonth,
    CategoryTotal,
    DashboardAlert,
    DashboardSummary,
    MeiCeiling,
    MeiCurrentMonth,
    MeiDas,
    MeiDashboard,
    TransactionScope,
    money,
)
from app.security import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

ALERT_WINDOW_DAYS = 7


def _sum_by_type(
    db: Session,
    user_id: int,
    transaction_type: str,
    transaction_status: str,
    start: date | None = None,
    end: date | None = None,
    scope: TransactionScope | None = None,
) -> Decimal:
    stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.user_id == user_id,
        Transaction.type == transaction_type,
        Transaction.status == transaction_status,
    )
    if start is not None and end is not None:
        stmt = stmt.where(Transaction.date >= start, Transaction.date < end)
    if scope is not None:
        stmt = stmt.where(Transaction.scope == scope.value)
    return money(db.scalar(stmt) or 0)


def _alerts(
    db: Session, user_id: int, scope: TransactionScope | None
) -> list[DashboardAlert]:
    today = date.today()
    horizon = today + timedelta(days=ALERT_WINDOW_DAYS)
    stmt = (
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.status == "pending",
            Transaction.due_date.is_not(None),
            Transaction.due_date <= horizon,
        )
        .order_by(Transaction.due_date.asc(), Transaction.id.asc())
    )
    if scope is not None:
        stmt = stmt.where(Transaction.scope == scope.value)
    alerts = []
    for t in db.scalars(stmt).all():
        days = (t.due_date - today).days
        alerts.append(
            DashboardAlert(
                id=t.id,
                description=t.description,
                amount=money(t.amount),
                type=t.type,
                category=t.category,
                scope=t.scope,
                due_date=t.due_date,
                alert_type="overdue" if days < 0 else "due_soon",
                days_until_due=days,
            )
        )
    return alerts


@router.get("/summary", response_model=DashboardSummary)
def summary(
    month: str | None = Query(default=None, pattern=MONTH_PATTERN),
    scope: TransactionScope | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardSummary:
    if month is None:
        today = date.today()
        month = f"{today.year:04d}-{today.month:02d}"
    start, end = parse_month(month)

    total_income = _sum_by_type(
        db, current_user.id, "income", "paid", start, end, scope
    )
    total_expense = _sum_by_type(
        db, current_user.id, "expense", "paid", start, end, scope
    )
    overall_balance = money(
        _sum_by_type(db, current_user.id, "income", "paid", scope=scope)
        - _sum_by_type(db, current_user.id, "expense", "paid", scope=scope)
    )
    pending_income = _sum_by_type(
        db, current_user.id, "income", "pending", scope=scope
    )
    pending_expense = _sum_by_type(
        db, current_user.id, "expense", "pending", scope=scope
    )

    category_stmt = (
        select(
            Transaction.category,
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .where(
            Transaction.user_id == current_user.id,
            Transaction.type == "expense",
            Transaction.status == "paid",
            Transaction.date >= start,
            Transaction.date < end,
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
    )
    if scope is not None:
        category_stmt = category_stmt.where(Transaction.scope == scope.value)
    category_rows = db.execute(category_stmt).all()

    return DashboardSummary(
        month=month,
        scope=scope,
        total_income=total_income,
        total_expense=total_expense,
        balance=money(total_income - total_expense),
        overall_balance=overall_balance,
        pending_income=pending_income,
        pending_expense=pending_expense,
        expenses_by_category=[
            CategoryTotal(category=category, total=money(total))
            for category, total in category_rows
        ],
        alerts=_alerts(db, current_user.id, scope),
    )


def _month_window(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


@router.get("/mei", response_model=MeiDashboard)
def mei_dashboard(
    year: int | None = Query(default=None, ge=2020, le=2040),
    activity: MeiActivity = MeiActivity.services,
    scope: TransactionScope = TransactionScope.business,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MeiDashboard:
    """Painel MEI: radar do teto, DAS, fluxo de caixa e compromissos.

    `year` simula a reforma (teto e DAS daquele ano, com a receita
    real lançada naquele ano); o fluxo de caixa e o mês atual são
    sempre os de hoje. A atividade do DAS é parâmetro (ainda não há
    cadastro de atividade no perfil). O radar considera só receitas
    do negócio, pagas e pendentes — receita bruta conta na venda,
    não no recebimento.
    """
    today = date.today()
    sim_year = year or today.year

    # --- Radar do teto ---
    year_start, year_end = date(sim_year, 1, 1), date(sim_year + 1, 1, 1)
    revenue_year = money(
        db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                Transaction.user_id == current_user.id,
                Transaction.type == "income",
                Transaction.scope == "business",
                Transaction.date >= year_start,
                Transaction.date < year_end,
            )
        )
        or 0
    )
    limit = ceiling_limit(sim_year)
    percent = (revenue_year / limit * 100) if limit else Decimal("0")
    remaining = money(limit - revenue_year)
    # Ritmo médio: receita do ano dividida pelos meses já decorridos
    # (ano corrente) ou 12 (ano passado/futuro simulado).
    elapsed_months = today.month if sim_year == today.year else 12
    monthly_pace = money(revenue_year / elapsed_months)
    if remaining <= 0:
        months_to_ceiling: int | None = 0
    elif monthly_pace > 0:
        months_to_ceiling = int(
            (remaining / monthly_pace).to_integral_value(rounding="ROUND_CEILING")
        )
    else:
        months_to_ceiling = None
    ceiling = MeiCeiling(
        year=sim_year,
        revenue_year=revenue_year,
        limit=limit,
        percent_used=round(float(percent), 2),
        remaining=remaining,
        alert_level=alert_level(percent),
        monthly_pace=monthly_pace,
        months_to_ceiling=months_to_ceiling,
    )

    # --- DAS do ano/atividade simulados ---
    components = das_components(sim_year, activity)
    due = next_das_due(today)
    das = MeiDas(
        year=sim_year,
        activity=activity.value,
        inss=components["inss"],
        icms=components["icms"],
        iss=components["iss"],
        cbs=components["cbs"],
        ibs=components["ibs"],
        total=components["total"],
        next_due_date=due,
        days_until_due=(due - today).days,
        estimated=sim_year > 2026,
    )

    # --- Fluxo de caixa: últimos 6 meses, só pagos ---
    cash_flow = []
    for delta in range(-5, 1):
        y, m = _shift_month(today.year, today.month, delta)
        start, end = _month_window(y, m)
        income = _sum_by_type(
            db, current_user.id, "income", "paid", start, end, scope
        )
        expense = _sum_by_type(
            db, current_user.id, "expense", "paid", start, end, scope
        )
        cash_flow.append(
            CashFlowMonth(
                month=f"{y:04d}-{m:02d}",
                income=income,
                expense=expense,
                balance=money(income - expense),
            )
        )

    current = cash_flow[-1]
    current_month = MeiCurrentMonth(
        month=current.month,
        income=current.income,
        expense=current.expense,
        balance=current.balance,
        pending_income=_sum_by_type(
            db, current_user.id, "income", "pending", scope=scope
        ),
        pending_expense=_sum_by_type(
            db, current_user.id, "expense", "pending", scope=scope
        ),
    )

    return MeiDashboard(
        year=sim_year,
        activity=activity.value,
        scope=scope,
        ceiling=ceiling,
        das=das,
        cash_flow=cash_flow,
        current_month=current_month,
        safe_pro_labore=safe_pro_labore(current.balance),
        upcoming=_alerts(db, current_user.id, scope),
    )
