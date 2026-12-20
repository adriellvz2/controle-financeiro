"""Ponto de entrada do controle financeiro (API + frontend)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registra os modelos no metadata)
from app.database import Base, engine
from app.routers import auth, dashboard, transactions

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Para um projeto deste tamanho, create_all basta. Num projeto maior,
    # o próximo passo seria gerenciar o schema com Alembic (migrations).
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Controle Financeiro",
    description=(
        "Controle financeiro para autônomos e MEI: API REST com FastAPI, "
        "autenticação JWT, dashboard de receitas e despesas e "
        "frontend servido pela própria aplicação."
    ),
    version="0.2.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
# GET /me também na raiz, como atalho do perfil do usuário logado.
app.add_api_route(
    "/me",
    auth.read_me,
    methods=["GET"],
    response_model=auth.UserOut,
    tags=["users"],
)
app.include_router(transactions.router)
app.include_router(dashboard.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


# Frontend vanilla (HTML/CSS/JS, sem build) servido pelo próprio FastAPI.
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
