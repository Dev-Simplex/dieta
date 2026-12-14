"""Chaves de agente, emitidas pela própria pessoa.

Até 14/09/2026 só o CLI criava chave, o que exige SSH no servidor. Isso serve para
uma casa e não serve para mais ninguém: se outra pessoa usar o app e quiser plugar o
agente dela, ela não pode depender de alguém com acesso à máquina.

Três regras:
  * a chave em claro aparece **uma vez**, na resposta da criação. Depois só o hash
    fica guardado, e nem o servidor consegue mostrá-la de novo;
  * escopo é escolhido na criação e não muda — chave nova é o caminho;
  * revogar não apaga: a linha fica com `revoked_at` para a auditoria saber o que
    aquela chave fez enquanto valia.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx
from ..security import new_agent_key

router = APIRouter(prefix="/agent-keys", tags=["agentes"])

Escopo = Literal["read", "write:diary", "write:body", "write:workout", "write:foods"]


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    scopes: list[Escopo] = Field(default_factory=lambda: ["read"])
    rate_limit: int = Field(default=60, ge=1, le=600)


def key_out(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(r["id"]),
        "name": r["name"],
        "scopes": list(r["scopes"] or ()),
        "rate_limit": r["rate_limit"],
        "last_used_at": r["last_used_at"],
        "revoked_at": r["revoked_at"],
        "created_at": r["created_at"],
    }


@router.get("")
async def list_keys(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return [
            key_out(r)
            for r in rows(await conn.fetch("SELECT * FROM agent_keys ORDER BY created_at DESC"))
        ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_key(body: KeyIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Cria a chave e devolve o valor em claro — a única vez que ele existe fora do agente."""
    if not body.scopes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha ao menos um escopo")
    raw, key_hash = new_agent_key()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(
            await conn.fetchrow(
                "INSERT INTO agent_keys (user_id, name, key_hash, scopes, rate_limit)"
                " VALUES ($1, $2, $3, $4, $5) RETURNING *",
                ctx.user_id,
                body.name.strip(),
                key_hash,
                body.scopes,
                body.rate_limit,
            )
        )
    return {**key_out(r), "key": raw}


@router.delete("/{key_id}")
async def revoke_key(key_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = await conn.fetchval(
            "UPDATE agent_keys SET revoked_at = now(), updated_at = now()"
            " WHERE id = $1 AND revoked_at IS NULL RETURNING id",
            key_id,
        )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chave não encontrada ou já revogada")
    return {"revoked": True}
