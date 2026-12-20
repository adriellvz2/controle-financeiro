"""Testes do resumo do dashboard, com valores conferidos à mão."""


def _create(client, headers, description, amount, type_, category, date):
    response = client.post(
        "/transactions",
        json={
            "description": description,
            "amount": amount,
            "type": type_,
            "category": category,
            "date": date,
        },
        headers=headers,
    )
    assert response.status_code == 201


def test_summary_month_values_and_categories(client, auth_headers):
    # Dezembro/2026
    _create(client, auth_headers, "Salário", "5000.00", "income",
            "salário", "2026-12-05")
    _create(client, auth_headers, "Freela", "800.50", "income",
            "outros", "2026-12-15")
    _create(client, auth_headers, "Aluguel", "1500.00", "expense",
            "moradia", "2026-12-10")
    _create(client, auth_headers, "Mercado", "600.25", "expense",
            "alimentação", "2026-12-12")
    _create(client, auth_headers, "Restaurante", "199.75", "expense",
            "alimentação", "2026-12-20")
    _create(client, auth_headers, "Ônibus", "100.00", "expense",
            "transporte", "2026-12-03")
    # Novembro: fora do mês, mas entra no saldo geral.
    _create(client, auth_headers, "Salário novembro", "5000.00", "income",
            "salário", "2026-11-05")
    _create(client, auth_headers, "Aluguel novembro", "1500.00", "expense",
            "moradia", "2026-11-10")

    response = client.get(
        "/dashboard/summary?month=2026-12", headers=auth_headers
    )
    assert response.status_code == 200
    summary = response.json()
    assert summary["month"] == "2026-12"
    assert summary["total_income"] == "5800.50"
    assert summary["total_expense"] == "2400.00"
    assert summary["balance"] == "3400.50"
    # Geral: (5000 + 5800.50) - (1500 + 2400) = 6900.50
    assert summary["overall_balance"] == "6900.50"
    # Despesas do mês por categoria, da maior para a menor.
    assert summary["expenses_by_category"] == [
        {"category": "moradia", "total": "1500.00"},
        {"category": "alimentação", "total": "800.00"},
        {"category": "transporte", "total": "100.00"},
    ]


def test_summary_empty_month_is_zero(client, auth_headers):
    response = client.get(
        "/dashboard/summary?month=2026-01", headers=auth_headers
    )
    assert response.status_code == 200
    summary = response.json()
    assert summary["total_income"] == "0.00"
    assert summary["total_expense"] == "0.00"
    assert summary["balance"] == "0.00"
    assert summary["overall_balance"] == "0.00"
    assert summary["expenses_by_category"] == []


def test_summary_cents_add_up_without_float_error(client, auth_headers):
    # 0.10 + 0.20 é o clássico caso que quebra com float (0.30000000004).
    _create(client, auth_headers, "Troco 1", "0.10", "income",
            "outros", "2026-12-01")
    _create(client, auth_headers, "Troco 2", "0.20", "income",
            "outros", "2026-12-02")

    summary = client.get(
        "/dashboard/summary?month=2026-12", headers=auth_headers
    ).json()
    assert summary["total_income"] == "0.30"
    assert summary["balance"] == "0.30"


def test_summary_requires_auth_and_valid_month(client, auth_headers):
    assert client.get("/dashboard/summary").status_code == 401
    assert (
        client.get("/dashboard/summary?month=dezembro", headers=auth_headers)
        .status_code
        == 422
    )
