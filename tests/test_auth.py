"""Testes de cadastro, login e perfil."""


def test_register_login_and_me(client):
    response = client.post(
        "/auth/register",
        json={
            "name": "Adriel Teste",
            "email": "adriel@example.com",
            "password": "senha-segura-123",
        },
    )
    assert response.status_code == 201
    assert response.json()["email"] == "adriel@example.com"

    response = client.post(
        "/auth/login",
        json={"email": "adriel@example.com", "password": "senha-segura-123"},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]

    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["name"] == "Adriel Teste"


def test_register_duplicate_email_returns_409(client):
    payload = {
        "name": "Adriel Teste",
        "email": "adriel@example.com",
        "password": "senha-segura-123",
    }
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_login_wrong_password_returns_401(client):
    client.post(
        "/auth/register",
        json={
            "name": "Adriel Teste",
            "email": "adriel@example.com",
            "password": "senha-segura-123",
        },
    )
    response = client.post(
        "/auth/login",
        json={"email": "adriel@example.com", "password": "senha-errada"},
    )
    assert response.status_code == 401


def test_me_without_token_returns_401(client):
    assert client.get("/me").status_code == 401


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_serves_frontend(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Painel MEI" in response.text
    assert "data-tema-btn" in response.text  # botão escuro/claro
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
