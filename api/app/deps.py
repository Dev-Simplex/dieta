"""Dependências FastAPI: contexto do ator (usuário logado ou agente com chave)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings
from .db import pool
from .ratelimit import bate_no_limite, quanto_falta
from .security import decode_access_token, sha256

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Ctx:
    user_id: str
    actor: str  # 'user:<id>' | 'agent:<nome>'
    email: str | None = None
    agent_key_id: str | None = None
    scopes: tuple[str, ...] = ()

    @property
    def is_agent(self) -> bool:
        return self.agent_key_id is not None

    def require_scope(self, scope: str) -> None:
        if self.is_agent and scope not in self.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Chave sem o escopo '{scope}'")


def today_local() -> date:
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


async def today_for_user(conn, user_id: str) -> date:
    """Data civil da pessoa; usa o fuso padrão se um cadastro antigo tiver fuso inválido."""
    timezone = await conn.fetchval("SELECT timezone FROM users WHERE id = $1", user_id)
    try:
        return datetime.now(ZoneInfo(timezone or get_settings().timezone)).date()
    except ZoneInfoNotFoundError:
        return today_local()


async def get_ctx(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_agent_key: str | None = Header(default=None, alias="X-Agent-Key"),
) -> Ctx:
    if x_agent_key:
        row = await pool().fetchrow("SELECT * FROM fn_agent_key_lookup($1)", sha256(x_agent_key))
        if row is None or row["revoked_at"] is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Chave de agente inválida ou revogada")
        # o limite por chave estava no schema desde o começo e ninguém o lia
        if bate_no_limite(f"agente:{row['id']}", row["rate_limit"]):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Essa chave passou de {row['rate_limit']} requisições por minuto",
                headers={"Retry-After": str(quanto_falta(f"agente:{row['id']}"))},
            )
        await pool().execute("UPDATE agent_keys SET last_used_at = now() WHERE id = $1", row["id"])
        return Ctx(
            user_id=str(row["user_id"]),
            actor=f"agent:{row['name']}",
            agent_key_id=str(row["id"]),
            scopes=tuple(row["scopes"] or ()),
        )
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado")
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token inválido ou expirado") from e
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token sem subject")
    return Ctx(user_id=str(user_id), actor=f"user:{user_id}", email=payload.get("email"))


async def get_user_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    """Rotas de pessoa: agente não entra (usa /agent/*)."""
    if ctx.is_agent:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agentes usam as rotas /agent/*")
    return ctx


async def get_agent_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    """Rotas /agent/*: aceita agente com chave OU a própria pessoa logada (para testar)."""
    return ctx
