"""Dieta — API.

uv run uvicorn app.main:app --reload --port 8042
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .conector import Conector
from .conector import pages as conector_pages
from .config import get_settings
from .migrate import run_migrations
from .routers import (
    agent,
    agent_keys,
    auth,
    body,
    copilot,
    diary,
    foods,
    goals,
    history,
    plan,
    prep,
    recipes,
    training,
    training_calendar,
)

conector = Conector()
log = logging.getLogger("dieta")
# O uvicorn só configura os próprios loggers; sem um handler, os avisos INFO do app (migrations
# aplicadas, e-mail aceito pelo SMTP) sumiam do log do contêiner.
_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
log.addHandler(_handler)
log.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # As migrations correm no boot: um deploy não exige passo manual, e a API não sobe
    # com o banco atrás do código — melhor não responder do que responder errado.
    try:
        aplicadas = await run_migrations()
        if aplicadas:
            log.info("migrations aplicadas: %s", ", ".join(aplicadas))
    except Exception:
        log.exception("falha ao aplicar migrations; a API não vai subir")
        raise
    await db.connect()
    try:
        async with conector.lifespan():
            yield
    finally:
        await db.disconnect()


app = FastAPI(title="Dieta", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(goals.router)
app.include_router(foods.router)
app.include_router(plan.router)
app.include_router(diary.router)
app.include_router(history.router)
app.include_router(body.router)
app.include_router(recipes.router)
app.include_router(training.router)
app.include_router(training_calendar.router)
app.include_router(copilot.router)
app.include_router(prep.router)
app.include_router(agent_keys.router)
app.include_router(agent.router)
app.include_router(conector_pages.router)
# Por último: o conector MCP (/mcp, /authorize, /token, /register, /.well-known/oauth-*) responde
# o que as rotas acima não pegaram.
app.mount("/", conector)
