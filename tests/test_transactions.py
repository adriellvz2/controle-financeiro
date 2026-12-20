"""Testes de transações: CRUD, validações, filtros e isolamento."""

from decimal import Decimal


def _create(client, headers, **overrides):
    payload = {
        "description": "Mercado da semana",
        "amount": "250.90",
        "type": "expense",
        "category": "alimentação",
        "date": "2026-12-10",
    }
    payload.update(overrides)
    return client.post("/transactions", json=payload, headers=headers)


def test_create_and_list_transaction(client, auth_headers):
    response = _create(client, auth_headers)
    assert response.status_code == 201
    created = response.json()
    # Valor monetário serializado como string com 2 casas, sem float.
    assert created["amount"] == "250.90"
    assert Decimal(created["amount"]) == Decimal("250.90")
    assert created["category"] == "alimentação"

    response = client.get("/transactions", headers=auth_headers)
    assert response.status_code == 200
    assert [t["id"] for t in response.json()] == [created["id"]]

    response = client.get(
        f"/transactions/{created['id']}", headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["description"] == "Mercado da semana"


def test_transactions_require_auth(client):
    assert client.get("/transactions").status_code == 401
    assert _create(client, {}).status_code == 401


def test_other_user_cannot_see_or_touch_transaction(
    client, auth_headers, other_auth_headers
):
    created = _create(client, auth_headers).json()

    # Lista do outro usuário vem vazia...
    response = client.get("/transactions", headers=other_auth_headers)
    assert response.json() == []
    # ...e acessar/alterar/excluir pelo id responde 404, sem vazar existência.
    url = f"/transactions/{created['id']}"
    assert client.get(url, headers=other_auth_headers).status_code == 404
    assert client.delete(url, headers=other_auth_headers).status_code == 404
    payload = {
        "description": "Tentativa alheia",
        "amount": "1.00",
        "type": "expense",
        "category": "outros",
        "date": "2026-12-10",
    }
    assert (
        client.put(url, json=payload, headers=other_auth_headers).status_code
        == 404
    )


def test_validation_amount_and_type(client, auth_headers):
    assert _create(client, auth_headers, amount="0").status_code == 422
    assert _create(client, auth_headers, amount="-10.00").status_code == 422
    # Fração de centavo não é aceita.
    assert _create(client, auth_headers, amount="10.999").status_code == 422
    assert _create(client, auth_headers, type="investimento").status_code == 422
    assert _create(client, auth_headers, category="a").status_code == 422
    assert _create(client, auth_headers, category="casa!").status_code == 422


def test_category_is_normalized_and_free_categories_work(
    client, auth_headers
):
    response = _create(client, auth_headers, category="  Pets  ")
    assert response.status_code == 201
    assert response.json()["category"] == "pets"


def test_filters_month_type_and_category(client, auth_headers):
    _create(client, auth_headers, description="Salário", amount="5000.00",
            type="income", category="salário", date="2026-12-05")
    _create(client, auth_headers, description="Mercado", amount="300.00",
            date="2026-12-10")
    _create(client, auth_headers, description="Ônibus", amount="50.00",
            category="transporte", date="2026-12-11")
    _create(client, auth_headers, description="Mercado de novembro",
            amount="200.00", date="2026-11-10")

    response = client.get("/transactions?month=2026-12", headers=auth_headers)
    descriptions = [t["description"] for t in response.json()]
    # Só dezembro, ordenado por data desc.
    assert descriptions == ["Ônibus", "Mercado", "Salário"]

    response = client.get(
        "/transactions?month=2026-12&type=income", headers=auth_headers
    )
    assert [t["description"] for t in response.json()] == ["Salário"]

    response = client.get(
        "/transactions?category=alimentação", headers=auth_headers
    )
    assert len(response.json()) == 2

    assert (
        client.get("/transactions?month=2026-13", headers=auth_headers)
        .status_code
        == 422
    )


def test_update_and_delete_transaction(client, auth_headers):
    created = _create(client, auth_headers).json()
    url = f"/transactions/{created['id']}"

    response = client.put(
        url,
        json={
            "description": "Mercado do mês",
            "amount": "400.00",
            "type": "expense",
            "category": "alimentação",
            "date": "2026-12-12",
            "notes": "compra grande",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["amount"] == "400.00"
    assert response.json()["notes"] == "compra grande"

    assert client.delete(url, headers=auth_headers).status_code == 204
    assert client.get(url, headers=auth_headers).status_code == 404
    assert client.get("/transactions", headers=auth_headers).json() == []
