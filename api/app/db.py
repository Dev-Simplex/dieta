"""Pool asyncpg da API (papel dieta_app) e contexto de usuário para RLS.

Toda consulta em nome de um usuário roda dentro de uma transação com
`SET LOCAL app.user_id` e `SET LOCAL app.actor`. As políticas RLS leem
`app.user_id`; os triggers de auditoria leem `app.actor`. Fora desse contexto,
`app_user_id()` é NULL e as políticas não devolvem linha nenhuma.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

from .config import get_settings

_pool: asyncpg.Pool | None = None


async def _init_conn(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await conn.set_type_codec("json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def connect(dsn: str | None = None) -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=dsn or get_settings().app_database_url,
            min_size=1,
            max_size=10,
            init=_init_conn,
        )
    return _pool


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Pool de banco não inicializado.")
    return _pool


@asynccontextmanager
async def user_conn(user_id: str, actor: str | None = None) -> AsyncIterator[asyncpg.Connection]:
    """Conexão em transação, com o contexto do usuário aplicado (RLS + auditoria)."""
    async with pool().acquire() as conn:
        async with conn.transaction():
            await set_context(conn, user_id, actor or f"user:{user_id}")
            yield conn


async def set_context(conn: asyncpg.Connection, user_id: str | None, actor: str) -> None:
    # set_config(..., is_local=true) equivale a SET LOCAL: morre com a transação.
    await conn.execute("SELECT set_config('app.user_id', $1, true)", user_id or "")
    await conn.execute("SELECT set_config('app.actor', $1, true)", actor)


def rows(records: list[asyncpg.Record]) -> list[dict[str, Any]]:
    return [dict(r) for r in records]


def row(record: asyncpg.Record | None) -> dict[str, Any] | None:
    return dict(record) if record is not None else None
