# Controle Financeiro

[![CI](https://github.com/adriellvz2/controle-financeiro/actions/workflows/ci.yml/badge.svg)](https://github.com/adriellvz2/controle-financeiro/actions/workflows/ci.yml)

Aplicação **full-stack** de controle financeiro pessoal, construída com
**Python + FastAPI** como projeto de portfólio back-end/full-stack.
O frontend (HTML/CSS/JS vanilla, sem build) é servido pela própria API:
é só subir o servidor e abrir o navegador.

O foco do projeto é mostrar um produto completo e usável: autenticação,
regras de negócio, dinheiro tratado sem erro de float, agregações SQL
para o dashboard, testes automatizados, CI e ambiente reproduzível
com Docker.

## Funcionalidades

- Cadastro e login de usuários com senha protegida por hash
- Autenticação com token JWT (`Authorization: Bearer <token>`)
- Transações de receita e despesa, com descrição, valor, categoria,
  data e observações
- Categorias sugeridas (salário, moradia, alimentação, transporte,
  lazer, saúde, educação, outros) e categorias livres normalizadas
- Filtros por mês (`YYYY-MM`), tipo e categoria, ordenação por data
- Dashboard do mês: receitas, despesas, saldo do mês, saldo geral e
  despesas por categoria, calculados com `SUM`/`GROUP BY` no banco
- Valores monetários em `Decimal`/`Numeric`, serializados como string
  com 2 casas (`"123.45"`) — nada de `0.1 + 0.2 = 0.30000000004`
- Cada usuário enxerga apenas as próprias transações (acessar a de
  outra conta responde `404`, sem vazar a existência do dado)
- Interface web responsiva em pt-BR: login/cadastro, cards de resumo,
  barras de despesas por categoria, formulário com edição e exclusão,
  filtro de mês e valores formatados em BRL (`Intl.NumberFormat`)
- Endpoint de saúde (`GET /health`) e documentação interativa
  automática do FastAPI em `/docs`

## Stack

| Camada | Tecnologia |
| --- | --- |
| Linguagem | Python 3.12 |
| Framework web | FastAPI |
| Frontend | HTML + CSS + JavaScript vanilla (sem build, sem CDN) |
| Validação de dados | Pydantic |
| ORM | SQLAlchemy 2 |
| Banco de dados | PostgreSQL (Docker) ou SQLite (local/testes) |
| Autenticação | JWT (python-jose), hash de senha PBKDF2-HMAC-SHA256 |
| Testes | pytest + TestClient |
| Container | Docker + Docker Compose |
| CI | GitHub Actions (testes a cada push/PR) |

> **Sobre o hash de senha:** em vez de `passlib`/`bcrypt`, que costumam
> dar problema de compatibilidade, o projeto usa
> `hashlib.pbkdf2_hmac` da biblioteca padrão do Python, com salt
> aleatório por senha e 600 mil iterações.

> **Sobre dinheiro:** `amount` é sempre positivo e quem diz se o valor
> entra ou sai é o campo `type` (`income`/`expense`). O valor é
> `Decimal` no Python, `Numeric(12, 2)` no banco e string com 2 casas
> no JSON, então os centavos nunca se perdem em erro de float.

## Estrutura do projeto

```text
controle-financeiro/
├── app/
│   ├── main.py            # aplicação FastAPI, /health, frontend em /
│   ├── database.py        # engine/sessão SQLAlchemy (DATABASE_URL)
│   ├── models.py          # User e Transaction
│   ├── schemas.py         # schemas Pydantic e normalização de valores
│   ├── security.py        # hash de senha e JWT
│   ├── routers/
│   │   ├── auth.py        # cadastro, login e perfil
│   │   ├── transactions.py# CRUD de transações e filtros
│   │   └── dashboard.py   # resumo com agregações SQL
│   └── static/
│       ├── index.html     # tela única (login + dashboard)
│       ├── styles.css
│       └── app.js         # fetch na API, token no localStorage
├── tests/                 # pytest (auth, transações, dashboard, front)
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml     # API + PostgreSQL
├── requirements.txt
└── requirements-dev.txt
```

## Como rodar

### Local (SQLite, sem instalar banco)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Abra <http://localhost:8000> para usar a interface, ou
<http://localhost:8000/docs> para explorar a API.

### Com Docker (API + PostgreSQL)

```bash
docker compose up --build
```

A aplicação sobe em <http://localhost:8000>, já conectada ao Postgres
do compose. Para trocar segredos e senhas, copie `.env.example` para
`.env` e ajuste os valores (nunca commite o `.env` real).

## Endpoints

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| GET | `/` | não | Interface web (frontend) |
| GET | `/health` | não | Saúde da aplicação |
| POST | `/auth/register` | não | Cadastro (201; e-mail duplicado → 409) |
| POST | `/auth/login` | não | Login, retorna JWT (senha errada → 401) |
| GET | `/me` | sim | Perfil do usuário logado |
| POST | `/transactions` | sim | Cria transação (201) |
| GET | `/transactions` | sim | Lista as próprias; filtros `month`, `type`, `category` |
| GET | `/transactions/{id}` | sim | Detalhe (de outro usuário → 404) |
| PUT | `/transactions/{id}` | sim | Atualiza a transação |
| DELETE | `/transactions/{id}` | sim | Exclui a transação (204) |
| GET | `/dashboard/summary` | sim | Resumo do mês (`?month=YYYY-MM`) |

### Exemplo de uso

```bash
# Cadastro e login
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name": "Adriel", "email": "adriel@exemplo.com", "password": "senha-segura-123"}'

TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "adriel@exemplo.com", "password": "senha-segura-123"}' \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

# Nova despesa
curl -X POST http://localhost:8000/transactions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"description": "Mercado da semana", "amount": "250.90",
       "type": "expense", "category": "alimentação", "date": "2026-12-10"}'

# Resumo do mês
curl "http://localhost:8000/dashboard/summary?month=2026-12" \
  -H "Authorization: Bearer $TOKEN"
```

Resposta do resumo (valores monetários como string, 2 casas):

```json
{
  "month": "2026-12",
  "total_income": "5800.50",
  "total_expense": "2400.00",
  "balance": "3400.50",
  "overall_balance": "6900.50",
  "expenses_by_category": [
    {"category": "moradia", "total": "1500.00"},
    {"category": "alimentação", "total": "800.00"},
    {"category": "transporte", "total": "100.00"}
  ]
}
```

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Os testes usam um banco SQLite em memória isolado e cobrem cadastro e
login, isolamento entre usuários, validações de valor/tipo/categoria,
filtros, atualização e exclusão, os valores do dashboard conferidos à
mão (incluindo o caso `0.10 + 0.20 = 0.30`) e a página inicial do
frontend. O GitHub Actions roda a mesma suíte a cada push e pull
request para a `main`.

## Próximos passos

- [ ] Migrations com Alembic em vez de `create_all`
- [ ] Metas de economia e orçamento por categoria, com alertas
- [ ] Transações recorrentes (aluguel, assinaturas)
- [ ] Exportação CSV e importação de extrato
- [ ] Gráfico de evolução do saldo nos últimos meses
- [ ] Refresh token e recuperação de senha
- [x] CI no GitHub Actions rodando os testes a cada push
- [ ] Deploy público com HTTPS

## Licença

Projeto de estudo/portfólio. Sinta-se livre para usar como referência.
