"""Rotas de transações financeiras do usuário logado."""

import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Transaction, User
from app.schemas import (
    TransactionCreate,
    TransactionOut,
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
        date=payload.date,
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
    stmt = stmt.order_by(Transaction.date.desc(), Transaction.id.desc())
    return list(db.scalars(stmt).all())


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
    transaction.date = payload.date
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
