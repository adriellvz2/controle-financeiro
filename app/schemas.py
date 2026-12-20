"""Schemas Pydantic de entrada e saída da API."""

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_serializer,
    field_validator,
)

CENT = Decimal("0.01")

# Categorias sugeridas na interface. A API também aceita categorias
# livres razoáveis (texto curto, normalizado para minúsculas), para o
# usuário não ficar preso a uma lista fechada.
SUGGESTED_CATEGORIES = [
    # Negócio (autônomo/MEI)
    "serviços",
    "vendas",
    "material/insumos",
    "transporte",
    "imposto/das",
    "pró-labore",
    "ferramentas/software",
    "marketing",
    # Pessoal
    "salário",
    "moradia",
    "alimentação",
    "lazer",
    "saúde",
    "educação",
    "outros",
]

_CATEGORY_RE = re.compile(r"^[a-zà-ÿ0-9][a-zà-ÿ0-9 \-/]*$")


def money(value: Decimal | int | float | str) -> Decimal:
    """Normaliza um valor monetário para exatamente 2 casas decimais.

    Passar por str() evita carregar o erro binário de um float vindo
    de um SUM no SQLite; no Postgres o Numeric já é exato.
    """
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class TransactionType(str, Enum):
    income = "income"
    expense = "expense"


class TransactionScope(str, Enum):
    business = "business"
    personal = "personal"


class TransactionStatus(str, Enum):
    paid = "paid"
    pending = "pending"


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TransactionBase(BaseModel):
    description: str = Field(min_length=2, max_length=160)
    # Sempre positivo; quem diz se entra ou sai é o campo `type`.
    # No máximo 2 casas decimais: centavos, sem fração de centavo.
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    type: TransactionType
    category: str = Field(min_length=2, max_length=40)
    # Defaults preservam o comportamento antigo: quem não envia os
    # campos novos cria um lançamento do negócio já realizado.
    scope: TransactionScope = TransactionScope.business
    status: TransactionStatus = TransactionStatus.paid
    date: date
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("description", "notes", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, value: object) -> object:
        if isinstance(value, str):
            value = re.sub(r"\s+", " ", value.strip().lower())
            if value and not _CATEGORY_RE.match(value):
                raise ValueError(
                    "Categoria deve conter apenas letras, números, "
                    "espaços, hífen e barra."
                )
        return value


class TransactionCreate(TransactionBase):
    pass


class TransactionUpdate(TransactionBase):
    """Atualização completa (PUT): todos os campos são reenviados."""


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    description: str
    amount: Decimal
    type: TransactionType
    category: str
    scope: TransactionScope
    status: TransactionStatus
    date: date
    due_date: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount")
    def _serialize_amount(self, value: Decimal) -> str:
        # String com 2 casas ("123.45"): sem erro de float no JSON.
        return str(money(value))


class CategoryTotal(BaseModel):
    category: str
    total: Decimal

    @field_serializer("total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(money(value))


class DashboardAlert(BaseModel):
    """Conta pendente vencida ou vencendo nos próximos 7 dias."""

    id: int
    description: str
    amount: Decimal
    type: TransactionType
    category: str
    scope: TransactionScope
    due_date: date
    # "overdue" (vencida) ou "due_soon" (vence em até 7 dias).
    alert_type: str
    # Negativo quando já venceu (ex.: -3 = venceu há 3 dias).
    days_until_due: int

    @field_serializer("amount")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(money(value))


class DashboardSummary(BaseModel):
    month: str
    # Filtro de escopo aplicado ("business"/"personal") ou None = todos.
    scope: TransactionScope | None = None
    # Totais realizados do mês: apenas transações pagas (status=paid).
    total_income: Decimal
    total_expense: Decimal
    # Saldo do mês selecionado (receitas - despesas pagas do mês).
    balance: Decimal
    # Saldo geral realizado, somando todas as transações pagas.
    overall_balance: Decimal
    # Pendentes em aberto (todas, não só do mês): receitas a receber
    # e despesas a pagar.
    pending_income: Decimal = Decimal("0.00")
    pending_expense: Decimal = Decimal("0.00")
    expenses_by_category: list[CategoryTotal]
    alerts: list[DashboardAlert] = []

    @field_serializer(
        "total_income",
        "total_expense",
        "balance",
        "overall_balance",
        "pending_income",
        "pending_expense",
    )
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))


# ---------- Painel MEI (GET /dashboard/mei) ----------


class MeiCeiling(BaseModel):
    """Radar do Teto: quanto do limite anual já foi usado."""

    year: int
    # Receita bruta do ano (negócio, pagas + pendentes: conta na venda).
    revenue_year: Decimal
    limit: Decimal
    percent_used: float
    remaining: Decimal
    # "ok" (<70%), "attention" (70–90%), "critical" (90–100%),
    # "exceeded" (>=100%).
    alert_level: str
    monthly_pace: Decimal
    # Meses até encostar no teto no ritmo atual; None sem ritmo
    # (sem receita no ano) e 0 quando já estourou.
    months_to_ceiling: int | None

    @field_serializer("revenue_year", "limit", "remaining", "monthly_pace")
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))


class MeiDas(BaseModel):
    """Composição do DAS mensal no ano/atividade simulados."""

    year: int
    activity: str
    inss: Decimal
    icms: Decimal
    iss: Decimal
    cbs: Decimal
    ibs: Decimal
    total: Decimal
    next_due_date: date
    days_until_due: int
    # True quando o ano é projeção (2027+), não valor oficial vigente.
    estimated: bool

    @field_serializer("inss", "icms", "iss", "cbs", "ibs")
    def _serialize_components(self, value: Decimal) -> str:
        # 3 casas: CBS/IBS do MEI têm frações de centavo (0.994).
        return str(Decimal(str(value)).quantize(Decimal("0.001")))

    @field_serializer("total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(money(value))


class CashFlowMonth(BaseModel):
    month: str  # "YYYY-MM"
    income: Decimal
    expense: Decimal
    balance: Decimal

    @field_serializer("income", "expense", "balance")
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))


class MeiCurrentMonth(BaseModel):
    month: str
    income: Decimal
    expense: Decimal
    balance: Decimal
    pending_income: Decimal
    pending_expense: Decimal

    @field_serializer(
        "income", "expense", "balance", "pending_income", "pending_expense"
    )
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))


class MeiDashboard(BaseModel):
    year: int
    activity: str
    scope: TransactionScope
    ceiling: MeiCeiling
    das: MeiDas
    cash_flow: list[CashFlowMonth]
    current_month: MeiCurrentMonth
    safe_pro_labore: Decimal
    # Contas pendentes vencidas/vencendo em 7 dias (mesmos alertas do
    # resumo), para a seção "Próximos compromissos".
    upcoming: list[DashboardAlert] = []

    @field_serializer("safe_pro_labore")
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))
