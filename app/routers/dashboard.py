"""Resumo do dashboard, calculado com agregações SQL."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Transaction, User
from app.routers.transactions import MONTH_PATTERN, parse_month
from app.schemas import CategoryTotal, DashboardSummary, money
from app.security import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _sum_by_type(
    db: Session,
    user_id: int,
    transaction_type: str,
    start: date | None = None,
    end: date | None = None,
) -> Decimal:
    stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.user_id == user_id,
        Transaction.type == transaction_type,
    )
    if start is not None and end is not None:
        stmt = stmt.where(Transaction.date >= start, Transaction.date < end)
    return money(db.scalar(stmt) or 0)


@router.get("/summary", response_model=DashboardSummary)
def summary(
    month: str | None = Query(default=None, pattern=MONTH_PATTERN),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardSummary:
    if month is None:
        today = date.today()
        month = f"{today.year:04d}-{today.month:02d}"
    start, end = parse_month(month)

    total_income = _sum_by_type(db, current_user.id, "income", start, end)
    total_expense = _sum_by_type(db, current_user.id, "expense", start, end)
    overall_balance = money(
        _sum_by_type(db, current_user.id, "income")
        - _sum_by_type(db, current_user.id, "expense")
    )

    category_rows = db.execute(
        select(
            Transaction.category,
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .where(
            Transaction.user_id == current_user.id,
            Transaction.type == "expense",
            Transaction.date >= start,
            Transaction.date < end,
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()

    return DashboardSummary(
        month=month,
        total_income=total_income,
        total_expense=total_expense,
        balance=money(total_income - total_expense),
        overall_balance=overall_balance,
        expenses_by_category=[
            CategoryTotal(category=category, total=money(total))
            for category, total in category_rows
        ],
    )
