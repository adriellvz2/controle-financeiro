# Controle Financeiro

[![CI](https://github.com/adriellvz2/controle-financeiro/actions/workflows/ci.yml/badge.svg)](https://github.com/adriellvz2/controle-financeiro/actions/workflows/ci.yml)

Aplicação **full-stack** de controle financeiro para **autônomos e MEI**,
construída com **Python + FastAPI**. Nasceu como projeto de portfólio
back-end/full-stack e está virando produto: separa o dinheiro do negócio
do pessoal e mostra quanto tem a receber, a pagar e o que está vencendo.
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
- **Separação negócio x pessoal**: campo `scope`
  (`business`/`personal`, padrão `business`) em cada lançamento, com
  filtro na listagem e no dashboard
- **Contas a receber e a pagar**: campo `status` (`paid`/`pending`,
  padrão `paid`) e `due_date` (vencimento) opcional
- Categorias sugeridas para MEI (serviços, vendas, material/insumos,
  transporte, imposto/das, pró-labore, ferramentas/software, marketing)
  e pessoais (salário, moradia, alimentação, lazer, saúde, educação,
  outros), além de categorias livres normalizadas
- Filtros por mês (`YYYY-MM`), tipo, categoria, escopo e status,
  ordenação por data
- Dashboard do mês: receitas, despesas, saldo do mês, saldo geral e
  despesas por categoria, calculados com `SUM`/`GROUP BY` no banco.
  **Os totais realizados consideram apenas transações pagas**
  (`status=paid`); pendentes aparecem nos totais **a receber**
  (receitas pendentes) e **a pagar** (despesas pendentes), somando
  todas as pendências em aberto
- **Alertas de vencimento** no dashboard: contas pendentes vencidas ou
  vencendo nos próximos 7 dias (o DAS entra como despesa pendente na
  categoria `imposto/das`, sem entidade separada)
- **Exportação CSV do mês** (`GET /transactions/export?month=YYYY-MM`):
  separador `;`, datas e valores em pt-BR, pronta para abrir no Excel
  e mandar para o contador
- Valores monetários em `Decimal`/`Numeric`, serializados como string
  com 2 casas (`"123.45"`) — nada de `0.1 + 0.2 = 0.30000000004`
- Cada usuário enxerga apenas as próprias transações (acessar a de
  outra conta responde `404`, sem vazar a existência do dado)
- **Painel MEI** (`GET /dashboard/mei`): dashboard em vidro
  (glassmorphism minimalista) com **tema escuro e claro** e botão
  para trocar (salvo no navegador; padrão segue o sistema):
  - **Entrou / Saiu / Pode tirar**: mês atual realizado, pendências
    a receber/pagar e pró-labore seguro (70% do saldo positivo do
    mês, arredondado para baixo em múltiplos de R$ 50)
  - **Radar do Teto**: receita bruta do ano (negócio, pagas +
    pendentes — conta na venda) contra o teto do MEI (R$ 81 mil em
    2026, R$ 110 mil em 2027, R$ 140 mil a partir de 2028), com
    termômetro, nível de alerta (ok/atenção/crítico/estourou) e
    projeção de meses até encostar no limite pelo ritmo médio
  - **DAS com a reforma**: composição da guia (INSS + ISS/ICMS e,
    de 2027 em diante, CBS/IBS entrando enquanto ISS/ICMS saem até
    2033), próximo vencimento (dia 20) e slider de ano 2026–2033
    para simular a transição; a atividade (serviços/comércio/ambos)
    é parâmetro da requisição, ainda não é cadastro no perfil
  - **Fluxo de caixa** dos últimos 6 meses (só pagos) com barras
    clicáveis e **próximos compromissos** (DAS + contas vencendo)
  - ⚠️ Valores do DAS de 2027 em diante são **estimativa** para
    visualização (INSS pelo salário mínimo anunciado e interpolação
    da transição), não a guia oficial
- Interface web responsiva em pt-BR: login/cadastro, cards de resumo
  (incluindo a receber/a pagar), seção de alertas de contas vencendo,
  barras de despesas por categoria, formulário com escopo/status/
  vencimento, edição e exclusão, filtros de mês/escopo/status, botão
  de exportar CSV e valores formatados em BRL (`Intl.NumberFormat`)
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
| GET | `/transactions` | sim | Lista as próprias; filtros `month`, `type`, `category`, `scope`, `status` |
| GET | `/transactions/export` | sim | CSV do mês (`?month=YYYY-MM`, filtros `scope`/`status` opcionais) |
| GET | `/transactions/{id}` | sim | Detalhe (de outro usuário → 404) |
| PUT | `/transactions/{id}` | sim | Atualiza a transação |
| DELETE | `/transactions/{id}` | sim | Exclui a transação (204) |
| GET | `/dashboard/summary` | sim | Resumo do mês (`?month=YYYY-MM`, filtro `scope` opcional): realizados só com pagas, pendentes a receber/pagar e alertas de vencimento |
| GET | `/dashboard/mei` | sim | Painel MEI (`?year=2026–2033` simula teto/DAS da reforma, `activity=services|commerce|both`, `scope` opcional): radar do teto, composição do DAS, fluxo de 6 meses, pró-labore seguro e próximos compromissos |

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

# Nova despesa pendente (DAS a pagar, com vencimento)
curl -X POST http://localhost:8000/transactions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"description": "DAS de dezembro", "amount": "75.90",
       "type": "expense", "category": "imposto/das",
       "scope": "business", "status": "pending",
       "date": "2026-12-05", "due_date": "2026-12-20"}'

# Exportar o mês em CSV (para o contador)
curl "http://localhost:8000/transactions/export?month=2026-12" \
  -H "Authorization: Bearer $TOKEN" -o transacoes-2026-12.csv

# Resumo do mês
curl "http://localhost:8000/dashboard/summary?month=2026-12" \
  -H "Authorization: Bearer $TOKEN"
```

Resposta do resumo (valores monetários como string, 2 casas):

```json
{
  "month": "2026-12",
  "scope": null,
  "total_income": "5800.50",
  "total_expense": "2400.00",
  "balance": "3400.50",
  "overall_balance": "6900.50",
  "pending_income": "500.00",
  "pending_expense": "75.90",
  "alerts": [
    {"id": 7, "description": "DAS de dezembro", "amount": "75.90",
     "type": "expense", "category": "imposto/das", "scope": "business",
     "due_date": "2026-12-20", "alert_type": "due_soon",
     "days_until_due": 3}
  ],
  "expenses_by_category": [
    {"category": "moradia", "total": "1500.00"},
    {"category": "alimentação", "total": "800.00"},
    {"category": "transporte", "total": "100.00"}
  ]
}
```

## Deploy de teste (Render)

O arquivo `render.yaml` na raiz descreve um Blueprint do
[Render](https://render.com): um serviço web Docker (plano gratuito,
health check em `/health`) e um Postgres gratuito, com `DATABASE_URL`
ligada ao banco e `SECRET_KEY` gerada automaticamente.

Para subir:

1. Crie uma conta no Render entrando com o GitHub.
2. No painel, clique em **New → Blueprint**.
3. Selecione este repositório e a branch `feat/mvp-mei`.
4. Aplique o Blueprint e aguarde o build/deploy terminar. A URL pública
   aparece na página do serviço `controle-financeiro-mei`.

> **Avisos do plano gratuito:** é um ambiente de **teste**, não produção.
> O serviço dorme após 15 minutos sem uso e demora cerca de 1 minuto para
> acordar no primeiro acesso. O Postgres gratuito **expira em 30 dias**
> (os dados somem se não fizer upgrade). Não cadastre dados reais de
> clientes aqui.

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Os testes usam um banco SQLite em memória isolado e cobrem cadastro e
login, isolamento entre usuários, validações de valor/tipo/categoria,
filtros, atualização e exclusão, os valores do dashboard conferidos à
mão (incluindo o caso `0.10 + 0.20 = 0.30`), a página inicial do
frontend, o MVP MEI (escopo/status/vencimento, pendentes e alertas no
dashboard, exportação CSV com isolamento entre usuários) e o Painel
MEI (teto por ano, níveis de alerta, DAS 2026/2027/2033, fluxo de
6 meses e isolamento). O GitHub Actions roda a mesma suíte a cada push e pull
request para a `main`.

## Próximos passos

- [ ] Migrations com Alembic em vez de `create_all`
- [ ] Metas de economia e orçamento por categoria, com alertas
- [ ] Transações recorrentes (aluguel, assinaturas)
- [x] Exportação CSV do mês
- [ ] Importação de extrato
- [x] Gráfico de fluxo de caixa dos últimos 6 meses (Painel MEI)
- [ ] Refresh token e recuperação de senha
- [x] CI no GitHub Actions rodando os testes a cada push
- [ ] Deploy público com HTTPS (teste no Render via `render.yaml`; produção pendente)
- [ ] Cobrança da assinatura (Pix) e página de vendas
- [ ] Lembrete recorrente do DAS (gerar a conta todo mês)

## Licença

Projeto de estudo/portfólio. Sinta-se livre para usar como referência.
