"""Testes do MVP MEI: escopo, pendentes, alertas e exportação CSV."""

from datetime import date, timedelta


def _create(client, headers, **overrides):
    payload = {
        "description": "Serviço prestado",
        "amount": "1000.00",
        "type": "income",
        "category": "serviços",
        "date": "2026-12-10",
    }
    payload.update(overrides)
    return client.post("/transactions", json=payload, headers=headers)


def test_defaults_business_and_paid(client, auth_headers):
    # Cliente antigo, sem os campos novos: negócio e já realizado.
    created = _create(client, auth_headers).json()
    assert created["scope"] == "business"
    assert created["status"] == "paid"
    assert created["due_date"] is None


def test_create_scope_status_due_date(client, auth_headers):
    response = _create(
        client,
        auth_headers,
        description="DAS de dezembro",
        amount="75.90",
        type="expense",
        category="imposto/DAS",
        scope="business",
        status="pending",
        due_date="2026-12-20",
    )
    assert response.status_code == 201
    created = response.json()
    assert created["category"] == "imposto/das"
    assert created["scope"] == "business"
    assert created["status"] == "pending"
    assert created["due_date"] == "2026-12-20"


def test_invalid_scope_and_status_rejected(client, auth_headers):
    assert _create(client, auth_headers, scope="empresa").status_code == 422
    assert _create(client, auth_headers, status="atrasado").status_code == 422
    assert (
        _create(client, auth_headers, due_date="20/12/2026").status_code
        == 422
    )


def test_mei_categories_accepted(client, auth_headers):
    for category in [
        "serviços",
        "vendas",
        "material/insumos",
        "imposto/das",
        "pró-labore",
        "ferramentas/software",
        "marketing",
    ]:
        response = _create(client, auth_headers, category=category)
        assert response.status_code == 201, category
        assert response.json()["category"] == category


def test_filters_scope_and_status(client, auth_headers):
    _create(client, auth_headers, description="Serviço negócio")
    _create(
        client, auth_headers, description="Mercado pessoal",
        type="expense", category="alimentação", scope="personal",
    )
    _create(
        client, auth_headers, description="Cliente vai pagar depois",
        status="pending", due_date="2026-12-28",
    )

    response = client.get(
        "/transactions?month=2026-12&scope=personal", headers=auth_headers
    )
    assert [t["description"] for t in response.json()] == ["Mercado pessoal"]

    response = client.get(
        "/transactions?month=2026-12&status=pending", headers=auth_headers
    )
    assert [t["description"] for t in response.json()] == [
        "Cliente vai pagar depois"
    ]

    response = client.get(
        "/transactions?scope=business&status=paid", headers=auth_headers
    )
    assert [t["description"] for t in response.json()] == ["Serviço negócio"]

    assert (
        client.get("/transactions?scope=empresa", headers=auth_headers)
        .status_code
        == 422
    )


def test_update_scope_status_and_due_date(client, auth_headers):
    created = _create(
        client, auth_headers, status="pending", due_date="2026-12-28"
    ).json()
    # Cliente pagou: vira realizado e perde o vencimento.
    response = client.put(
        f"/transactions/{created['id']}",
        json={
            "description": "Serviço prestado",
            "amount": "1000.00",
            "type": "income",
            "category": "serviços",
            "scope": "business",
            "status": "paid",
            "date": "2026-12-28",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "paid"
    assert response.json()["due_date"] is None


def test_dashboard_pending_totals_and_paid_only_realized(
    client, auth_headers
):
    # Realizados em dezembro: 1000 receita, 300 despesa.
    _create(client, auth_headers, amount="1000.00")
    _create(
        client, auth_headers, description="Material", amount="300.00",
        type="expense", category="material/insumos",
    )
    # Pendentes: não entram nos realizados, entram em a receber/pagar.
    _create(
        client, auth_headers, description="A receber", amount="500.00",
        status="pending", due_date="2027-01-10",
    )
    _create(
        client, auth_headers, description="DAS", amount="75.90",
        type="expense", category="imposto/das",
        status="pending", due_date="2026-12-20",
    )
    # Pessoal pago: entra sem filtro, sai com scope=business.
    _create(
        client, auth_headers, description="Mercado", amount="200.00",
        type="expense", category="alimentação", scope="personal",
    )

    summary = client.get(
        "/dashboard/summary?month=2026-12", headers=auth_headers
    ).json()
    assert summary["total_income"] == "1000.00"
    assert summary["total_expense"] == "500.00"
    assert summary["balance"] == "500.00"
    assert summary["overall_balance"] == "500.00"
    assert summary["pending_income"] == "500.00"
    assert summary["pending_expense"] == "75.90"
    # Categoria só com despesas pagas (DAS pendente fica fora).
    assert summary["expenses_by_category"] == [
        {"category": "material/insumos", "total": "300.00"},
        {"category": "alimentação", "total": "200.00"},
    ]

    business = client.get(
        "/dashboard/summary?month=2026-12&scope=business",
        headers=auth_headers,
    ).json()
    assert business["scope"] == "business"
    assert business["total_expense"] == "300.00"
    assert business["balance"] == "700.00"
    assert business["pending_expense"] == "75.90"

    personal = client.get(
        "/dashboard/summary?month=2026-12&scope=personal",
        headers=auth_headers,
    ).json()
    assert personal["total_income"] == "0.00"
    assert personal["total_expense"] == "200.00"
    assert personal["pending_income"] == "0.00"


def test_dashboard_alerts_overdue_and_due_soon(client, auth_headers):
    today = date.today()
    overdue = (today - timedelta(days=3)).isoformat()
    soon = (today + timedelta(days=5)).isoformat()
    far = (today + timedelta(days=30)).isoformat()
    _create(
        client, auth_headers, description="DAS atrasado", amount="75.90",
        type="expense", category="imposto/das", status="pending",
        date=today.isoformat(), due_date=overdue,
    )
    _create(
        client, auth_headers, description="Cliente vencendo",
        status="pending", date=today.isoformat(), due_date=soon,
    )
    # Fora da janela de 7 dias: sem alerta.
    _create(
        client, auth_headers, description="Longe ainda",
        status="pending", date=today.isoformat(), due_date=far,
    )
    # Pago com vencimento passado: sem alerta.
    _create(
        client, auth_headers, description="Já pago", status="paid",
        date=today.isoformat(), due_date=overdue,
    )
    # Pendente sem vencimento: sem alerta.
    _create(client, auth_headers, description="Sem vencimento",
            status="pending", date=today.isoformat())

    month = f"{today.year:04d}-{today.month:02d}"
    summary = client.get(
        f"/dashboard/summary?month={month}", headers=auth_headers
    ).json()
    alerts = summary["alerts"]
    assert [a["description"] for a in alerts] == [
        "DAS atrasado",
        "Cliente vencendo",
    ]
    assert alerts[0]["alert_type"] == "overdue"
    assert alerts[0]["days_until_due"] == -3
    assert alerts[0]["category"] == "imposto/das"
    assert alerts[0]["amount"] == "75.90"
    assert alerts[1]["alert_type"] == "due_soon"
    assert alerts[1]["days_until_due"] == 5


def test_export_csv_month_content(client, auth_headers):
    _create(client, auth_headers, amount="1234.56")
    _create(
        client, auth_headers, description="DAS de dezembro",
        amount="75.90", type="expense", category="imposto/das",
        status="pending", date="2026-12-05", due_date="2026-12-20",
        notes="guia do mês",
    )
    # Outro mês: fora da exportação de dezembro.
    _create(client, auth_headers, description="Novembro",
            date="2026-11-10")

    response = client.get(
        "/transactions/export?month=2026-12", headers=auth_headers
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "transacoes-2026-12.csv" in response.headers[
        "content-disposition"
    ]
    text = response.content.decode("utf-8-sig")
    lines = [line for line in text.strip().splitlines() if line]
    assert lines[0] == (
        "data;vencimento;descrição;tipo;escopo;categoria;"
        "status;valor;observações"
    )
    # Ordenado por data: DAS (05/12) antes do serviço (10/12).
    assert lines[1] == (
        "05/12/2026;20/12/2026;DAS de dezembro;despesa;negócio;"
        "imposto/das;pendente;75,90;guia do mês"
    )
    assert lines[2] == (
        "10/12/2026;;Serviço prestado;receita;negócio;"
        "serviços;pago;1.234,56;"
    )
    assert "Novembro" not in text


def test_export_csv_requires_auth_and_isolates_users(
    client, auth_headers, other_auth_headers
):
    _create(client, auth_headers)
    assert client.get("/transactions/export?month=2026-12").status_code == 401

    response = client.get(
        "/transactions/export?month=2026-12",
        headers=other_auth_headers,
    )
    assert response.status_code == 200
    text = response.content.decode("utf-8-sig")
    assert "Serviço prestado" not in text
    # Só o cabeçalho para quem não tem transações no mês.
    assert len([line for line in text.strip().splitlines() if line]) == 1

    assert (
        client.get(
            "/transactions/export?month=dezembro", headers=auth_headers
        ).status_code
        == 422
    )
