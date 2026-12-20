"""Testes do Painel MEI (GET /dashboard/mei)."""

from datetime import date, timedelta
from decimal import Decimal

from app.mei import MeiActivity, ceiling_limit, das_components, safe_pro_labore

TODAY = date.today()


def _lancar(client, headers, **overrides):
    payload = {
        "description": "Serviço prestado",
        "amount": "1000.00",
        "type": "income",
        "category": "serviços",
        "scope": "business",
        "status": "paid",
        "date": TODAY.isoformat(),
    }
    payload.update(overrides)
    response = client.post("/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _painel(client, headers, **params):
    response = client.get("/dashboard/mei", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# ---------- Regras puras ----------


def test_teto_por_ano():
    assert ceiling_limit(2026) == Decimal("81000")
    assert ceiling_limit(2027) == Decimal("110000")
    assert ceiling_limit(2028) == Decimal("140000")
    assert ceiling_limit(2033) == Decimal("140000")


def test_das_2026_servicos_e_comercio():
    servicos = das_components(2026, MeiActivity.services)
    assert servicos["total"] == Decimal("86.05")  # 81,05 INSS + 5 ISS
    assert servicos["cbs"] == 0 and servicos["ibs"] == 0
    comercio = das_components(2026, MeiActivity.commerce)
    assert comercio["total"] == Decimal("82.05")  # 81,05 + 1 ICMS
    ambos = das_components(2026, MeiActivity.both)
    assert ambos["total"] == Decimal("87.05")


def test_das_2027_entra_cbs_ibs():
    das = das_components(2027, MeiActivity.services)
    assert das["cbs"] == Decimal("0.994")
    assert das["ibs"] == Decimal("0.006")
    assert das["iss"] == Decimal("5")
    assert das["total"] == Decimal("93.15")  # 87,15 + 5 + 1,00


def test_das_2033_sem_iss_icms():
    das = das_components(2033, MeiActivity.both)
    assert das["iss"] == 0 and das["icms"] == 0
    assert das["cbs"] == Decimal("1") and das["ibs"] == Decimal("2")
    assert das["total"] == Decimal("90.15")  # 87,15 + 1 + 2


def test_pro_labore_seguro():
    assert safe_pro_labore(Decimal("4200")) == Decimal("2900.00")
    assert safe_pro_labore(Decimal("-100")) == Decimal("0.00")
    assert safe_pro_labore(Decimal("0")) == Decimal("0.00")


# ---------- Endpoint ----------


def test_painel_exige_login(client):
    assert client.get("/dashboard/mei").status_code == 401


def test_radar_do_teto_conta_pagas_e_pendentes_do_negocio(
    client, auth_headers
):
    _lancar(client, auth_headers, amount="50000.00")
    # Pendente conta: receita bruta é na venda, não no recebimento.
    _lancar(
        client, auth_headers, amount="10000.00", status="pending",
        due_date=(TODAY + timedelta(days=3)).isoformat(),
    )
    # Pessoal não entra no teto do MEI.
    _lancar(client, auth_headers, amount="9999.00", scope="personal")

    painel = _painel(client, auth_headers)
    teto = painel["ceiling"]
    assert teto["year"] == TODAY.year
    assert teto["revenue_year"] == "60000.00"
    esperado_limite = str(ceiling_limit(TODAY.year)) + ".00"
    assert teto["limit"] == esperado_limite
    assert teto["remaining"] == str(
        ceiling_limit(TODAY.year) - Decimal("60000")
    ) + ".00"


def test_radar_niveis_de_alerta(client, auth_headers):
    # Simula 2027 (teto 110 mil): 99 mil = 90% -> crítico.
    _lancar(
        client, auth_headers, amount="99000.00",
        date=date(2027, 6, 15).isoformat(),
    )
    painel = _painel(client, auth_headers, year=2027)
    assert painel["ceiling"]["percent_used"] == 90.0
    assert painel["ceiling"]["alert_level"] == "critical"
    assert painel["ceiling"]["months_to_ceiling"] is not None

    # 2028 (teto 140 mil) sem receita lançada: ok, sem projeção.
    painel = _painel(client, auth_headers, year=2028)
    assert painel["ceiling"]["alert_level"] == "ok"
    assert painel["ceiling"]["months_to_ceiling"] is None


def test_radar_estourou(client, auth_headers):
    _lancar(
        client, auth_headers, amount="90000.00",
        date=date(2026, 3, 10).isoformat(),
    )
    painel = _painel(client, auth_headers, year=2026)
    assert painel["ceiling"]["alert_level"] == "exceeded"
    assert painel["ceiling"]["months_to_ceiling"] == 0
    assert painel["ceiling"]["remaining"] == "-9000.00"


def test_das_no_endpoint_por_ano_e_atividade(client, auth_headers):
    painel = _painel(client, auth_headers, year=2026, activity="services")
    assert painel["das"]["total"] == "86.05"
    assert painel["das"]["estimated"] is False
    assert painel["das"]["days_until_due"] >= 0

    painel = _painel(client, auth_headers, year=2033, activity="both")
    assert painel["das"]["total"] == "90.15"
    assert painel["das"]["estimated"] is True
    assert painel["das"]["iss"] == "0.000"


def test_fluxo_de_caixa_seis_meses_so_pagos(client, auth_headers):
    _lancar(client, auth_headers, amount="3000.00")
    _lancar(
        client, auth_headers, amount="1000.00", type="expense",
        category="material/insumos",
    )
    # Pendente não entra no fluxo realizado.
    _lancar(client, auth_headers, amount="7777.00", status="pending")

    painel = _painel(client, auth_headers)
    fluxo = painel["cash_flow"]
    assert len(fluxo) == 6
    assert fluxo[-1]["month"] == f"{TODAY.year:04d}-{TODAY.month:02d}"
    assert fluxo[-1]["income"] == "3000.00"
    assert fluxo[-1]["expense"] == "1000.00"
    assert fluxo[-1]["balance"] == "2000.00"
    assert painel["current_month"]["pending_income"] == "7777.00"
    assert painel["safe_pro_labore"] == "1400.00"  # 70% de 2000


def test_compromissos_reaproveita_alertas(client, auth_headers):
    _lancar(
        client, auth_headers, description="DAS do mês", amount="86.05",
        type="expense", category="imposto/das", status="pending",
        due_date=(TODAY + timedelta(days=2)).isoformat(),
    )
    painel = _painel(client, auth_headers)
    assert len(painel["upcoming"]) == 1
    assert painel["upcoming"][0]["description"] == "DAS do mês"


def test_isolamento_entre_usuarios(client, auth_headers, other_auth_headers):
    _lancar(client, auth_headers, amount="50000.00")
    painel = _painel(client, other_auth_headers)
    assert painel["ceiling"]["revenue_year"] == "0.00"
    assert painel["current_month"]["income"] == "0.00"
    assert painel["upcoming"] == []
