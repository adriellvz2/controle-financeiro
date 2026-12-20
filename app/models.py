"""Modelos do banco de dados."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, nullable=False
    )

    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    # Numeric/Decimal, nunca float: dinheiro não pode perder centavos
    # por erro de representação binária.
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    # "income" (receita) ou "expense" (despesa); o sinal vem do tipo,
    # por isso amount é sempre positivo.
    type: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    category: Mapped[str] = mapped_column(
        String(40), index=True, nullable=False
    )
    # "business" (negócio) ou "personal" (pessoal): separa o dinheiro
    # do MEI/autônomo do dinheiro de casa. Default "business" para
    # registros e clientes antigos continuarem válidos.
    scope: Mapped[str] = mapped_column(
        String(10),
        index=True,
        nullable=False,
        default="business",
        server_default="business",
    )
    # "paid" (realizado) ou "pending" (a receber / a pagar).
    status: Mapped[str] = mapped_column(
        String(10),
        index=True,
        nullable=False,
        default="paid",
        server_default="paid",
    )
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    # Vencimento de contas pendentes; opcional para lançamentos pagos.
    due_date: Mapped[Optional[date]] = mapped_column(
        Date, index=True, nullable=True
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="transactions")
