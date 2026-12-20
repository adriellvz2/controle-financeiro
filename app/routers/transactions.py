"""Rotas de transações financeiras do usuário logado."""

import csv
import io
import re
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Transaction, User
from app.schemas import (
    TransactionCreate,
    TransactionOut,
    TransactionScope,
    TransactionStatus,
    TransactionType,
    TransactionUpdate,
    money,
)
from app.security import get_current_user

router = APIRouter(prefix="/transactions", tags=["transactions"])

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
_month_re = re.compile(MONTH_PATTERN)


def parse_month(month: str) -> tuple[date, date]:
    """Converte 'YYYY-MM' no intervalo [primeiro dia, primeiro do mês seguinte)."""
    if not _month_re.match(month):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Mês deve estar no formato YYYY-MM.",
        )
    year, month_number = (int(part) for part in month.split("-"))
    start = date(year, month_number, 1)
    end = (
        date(year + 1, 1, 1)
        if month_number == 12
        else date(year, month_number + 1, 1)
    )
    return start, end


def _get_own_transaction(
    db: Session, transaction_id: int, user: User
) -> Transaction:
    """Busca a transação garantindo que ela pertence ao usuário.

    Transação de outro usuário responde 404 (não 403): a API não
    confirma a existência de dados de outra conta.
    """
    transaction = db.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user.id,
        )
    )
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transação não encontrada.",
        )
    return transaction


@router.post(
    "", response_model=TransactionOut, status_code=status.HTTP_201_CREATED
)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Transaction:
    transaction = Transaction(
        user_id=current_user.id,
        description=payload.description,
        amount=money(payload.amount),
        type=payload.type.value,
        category=payload.category,
        scope=payload.scope.value,
        status=payload.status.value,
        date=payload.date,
        due_date=payload.due_date,
        notes=payload.notes,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    month: str | None = Query(default=None, pattern=MONTH_PATTERN),
    type: TransactionType | None = None,
    category: str | None = Query(default=None, min_length=1, max_length=40),
    scope: TransactionScope | None = None,
    status_filter: TransactionStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Transaction]:
    stmt = select(Transaction).where(Transaction.user_id == current_user.id)
    if month is not None:
        start, end = parse_month(month)
        stmt = stmt.where(Transaction.date >= start, Transaction.date < end)
    if type is not None:
        stmt = stmt.where(Transaction.type == type.value)
    if category is not None:
        stmt = stmt.where(
            Transaction.category == category.strip().lower()
        )
    if scope is not None:
        stmt = stmt.where(Transaction.scope == scope.value)
    if status_filter is not None:
        stmt = stmt.where(Transaction.status == status_filter.value)
    stmt = stmt.order_by(Transaction.date.desc(), Transaction.id.desc())
    return list(db.scalars(stmt).all())


_TYPE_LABELS = {"income": "receita", "expense": "despesa"}
_SCOPE_LABELS = {"business": "negócio", "personal": "pessoal"}
_STATUS_LABELS = {"paid": "pago", "pending": "pendente"}


def _format_brl_csv(value: Decimal) -> str:
    """1234.5 -> '1.234,50' (formato que o Excel pt-BR entende)."""
    quantized = money(value)
    integer, _, cents = f"{quantized:.2f}".partition(".")
    sign = ""
    if integer.startswith("-"):
        sign, integer = "-", integer[1:]
    groups = []
    while len(integer) > 3:
        groups.append(integer[-3:])
        integer = integer[:-3]
    groups.append(integer)
    return f"{sign}{'.'.join(reversed(groups))},{cents}"


# Precisa vir antes de GET /{transaction_id}, senão "export" seria
# interpretado como id de transação.
@router.get("/export")
def export_transactions_csv(
    month: str | None = Query(default=None, pattern=MONTH_PATTERN),
    scope: TransactionScope | None = None,
    status_filter: TransactionStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Exporta as transações do mês em CSV (separador ';', pt-BR).

    Sem `month`, exporta o mês atual. Apenas transações do próprio
    usuário, como em todas as rotas.
    """
    if month is None:
        today = date.today()
        month = f"{today.year:04d}-{today.month:02d}"
    start, end = parse_month(month)
    stmt = select(Transaction).where(
        Transaction.user_id == current_user.id,
        Transaction.date >= start,
        Transaction.date < end,
    )
    if scope is not None:
        stmt = stmt.where(Transaction.scope == scope.value)
    if status_filter is not None:
        stmt = stmt.where(Transaction.status == status_filter.value)
    stmt = stmt.order_by(Transaction.date.asc(), Transaction.id.asc())
    transactions = list(db.scalars(stmt).all())

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(
        [
            "data",
            "vencimento",
            "descrição",
            "tipo",
            "escopo",
            "categoria",
            "status",
            "valor",
            "observações",
        ]
    )
    for t in transactions:
        writer.writerow(
            [
                t.date.strftime("%d/%m/%Y"),
                t.due_date.strftime("%d/%m/%Y") if t.due_date else "",
                t.description,
                _TYPE_LABELS.get(t.type, t.type),
                _SCOPE_LABELS.get(t.scope, t.scope),
                t.category,
                _STATUS_LABELS.get(t.status, t.status),
                _format_brl_csv(t.amount),
                t.notes or "",
            ]
        )
    # BOM para o Excel abrir acentos corretamente.
    content = "\ufeff" + buffer.getvalue()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="transacoes-{month}.csv"'
            )
        },
    )


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Transaction:
    return _get_own_transaction(db, transaction_id, current_user)


@router.put("/{transaction_id}", response_model=TransactionOut)
def update_transaction(
    transaction_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Transaction:
    transaction = _get_own_transaction(db, transaction_id, current_user)
    transaction.description = payload.description
    transaction.amount = money(payload.amount)
    transaction.type = payload.type.value
    transaction.category = payload.category
    transaction.scope = payload.scope.value
    transaction.status = payload.status.value
    transaction.date = payload.date
    transaction.due_date = payload.due_date
    transaction.notes = payload.notes
    db.commit()
    db.refresh(transaction)
    return transaction


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    transaction = _get_own_transaction(db, transaction_id, current_user)
    db.delete(transaction)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
