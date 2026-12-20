"""Regras do Painel MEI: teto de faturamento e composição do DAS.

Valores de referência (reforma tributária do consumo, EC 132/2023 e
LC 214/2025; ampliação do teto pela LC 238/2026):

- Teto anual do MEI: R$ 81.000 em 2026, R$ 110.000 em 2027 e
  R$ 140.000 a partir de 2028.
- O MEI continua pagando um DAS mensal fixo: INSS (5% do salário
  mínimo) + ICMS (comércio) e/ou ISS (serviços). A partir de 2027
  entram parcelas fixas de CBS/IBS dentro da própria guia, enquanto
  ICMS/ISS diminuem gradualmente até sumirem em 2033.

ATENÇÃO — estimativas: o INSS de 2027 usa o salário mínimo anunciado
de R$ 1.743 (5% = R$ 87,15) e é mantido nos anos seguintes só para
simulação; na prática ele muda todo ano com o salário mínimo. Os
componentes de 2030–2032 são interpolação linear entre os valores
conhecidos de 2029 e 2033. Ou seja: 2026 é valor vigente; 2027 em
diante é projeção para o usuário visualizar a transição, não guia
oficial.
"""

from datetime import date
from decimal import Decimal
from enum import Enum


class MeiActivity(str, Enum):
    services = "services"
    commerce = "commerce"
    both = "both"


def ceiling_limit(year: int) -> Decimal:
    """Teto anual de receita bruta do MEI para o ano informado."""
    if year <= 2026:
        return Decimal("81000")
    if year == 2027:
        return Decimal("110000")
    return Decimal("140000")


def alert_level(percent_used: Decimal) -> str:
    """Nível do Radar do Teto a partir do percentual já usado."""
    if percent_used >= 100:
        return "exceeded"  # estourou o teto
    if percent_used >= 90:
        return "critical"  # crítico: a menos de 10% do limite
    if percent_used >= 70:
        return "attention"  # atenção
    return "ok"


# Componentes fixos do DAS por ano: (inss, icms, iss, cbs, ibs).
# icms/iss só entram conforme a atividade; cbs/ibs valem para todos.
_DAS_BY_YEAR: dict[int, tuple[Decimal, Decimal, Decimal, Decimal, Decimal]] = {
    2026: (Decimal("81.05"), Decimal("1"), Decimal("5"),
           Decimal("0"), Decimal("0")),
    2027: (Decimal("87.15"), Decimal("1"), Decimal("5"),
           Decimal("0.994"), Decimal("0.006")),
    2028: (Decimal("87.15"), Decimal("1"), Decimal("5"),
           Decimal("0.994"), Decimal("0.006")),
    2029: (Decimal("87.15"), Decimal("0.90"), Decimal("4.50"),
           Decimal("1"), Decimal("0.20")),
    # 2030–2032: interpolação linear (estimativa) entre 2029 e 2033.
    2030: (Decimal("87.15"), Decimal("0.675"), Decimal("3.375"),
           Decimal("1"), Decimal("0.65")),
    2031: (Decimal("87.15"), Decimal("0.45"), Decimal("2.25"),
           Decimal("1"), Decimal("1.10")),
    2032: (Decimal("87.15"), Decimal("0.225"), Decimal("1.125"),
           Decimal("1"), Decimal("1.55")),
    2033: (Decimal("87.15"), Decimal("0"), Decimal("0"),
           Decimal("1"), Decimal("2")),
}


def das_components(year: int, activity: MeiActivity) -> dict[str, Decimal]:
    """Composição do DAS mensal para o ano/atividade, com total.

    Anos fora da tabela usam o extremo mais próximo (antes de 2026 =
    2026; depois de 2033 = 2033, transição concluída).
    """
    clamped = min(max(year, 2026), 2033)
    inss, icms, iss, cbs, ibs = _DAS_BY_YEAR[clamped]
    if activity is MeiActivity.services:
        icms = Decimal("0")
    elif activity is MeiActivity.commerce:
        iss = Decimal("0")
    total = inss + icms + iss + cbs + ibs
    return {
        "inss": inss,
        "icms": icms,
        "iss": iss,
        "cbs": cbs,
        "ibs": ibs,
        "total": total,
    }


def next_das_due(today: date) -> date:
    """Próximo vencimento do DAS: dia 20 de cada mês."""
    if today.day <= 20:
        return date(today.year, today.month, 20)
    if today.month == 12:
        return date(today.year + 1, 1, 20)
    return date(today.year, today.month + 1, 20)


def safe_pro_labore(month_balance: Decimal) -> Decimal:
    """Pró-labore seguro: 70% do saldo positivo do mês.

    Arredonda para baixo em múltiplos de R$ 50 (valor "redondo" para
    transferir) e nunca fica negativo. É uma estimativa simples para
    não esvaziar o caixa, não uma recomendação contábil.
    """
    if month_balance <= 0:
        return Decimal("0.00")
    suggested = month_balance * Decimal("0.70")
    rounded = (suggested // Decimal("50")) * Decimal("50")
    return rounded.quantize(Decimal("0.01"))
