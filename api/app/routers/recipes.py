"""Receitas: um prato montado uma vez e lançado como uma linha só.

A conta é a mesma do resto do app — o motor resolve receita dentro do diário e do
plano desde a F1. Aqui entra o cadastro e a leitura.

Rendimento: se `yield_g` estiver preenchido, é o peso **depois de pronto** e a
nutrição por 100 g usa ele (arroz cru pesa menos que arroz cozido). Sem ele, vale a
soma dos ingredientes.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx
from ..motor import entry_nutrients
from ..services.nutrition import build_resolver, nutrients_out, num

router = APIRouter(prefix="/recipes", tags=["receitas"])


class ItemIn(BaseModel):
    food_id: str | None = None
    sub_recipe_id: str | None = None
    grams: Decimal = Field(gt=0)


class RecipeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: Literal["user", "family"] = "user"
    yield_g: Decimal | None = Field(default=None, gt=0)
    servings: Decimal | None = Field(default=None, gt=0)
    instructions: str | None = None
    items: list[ItemIn] = Field(default_factory=list)


class RecipePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    yield_g: Decimal | None = None
    servings: Decimal | None = None
    instructions: str | None = None
    items: list[ItemIn] | None = None


async def _out(conn, receita: dict[str, Any]) -> dict[str, Any]:
    """A receita com os itens nomeados e a nutrição do todo e de 100 g do pronto."""
    itens = rows(
        await conn.fetch(
            """
        SELECT i.*, coalesce(f.name, r.name) AS name
          FROM recipe_items i
          LEFT JOIN foods f ON f.id = i.food_id
          LEFT JOIN recipes r ON r.id = i.sub_recipe_id
         WHERE i.recipe_id = $1
         ORDER BY i.position, i.id
        """,
            receita["id"],
        )
    )
    rid = str(receita["id"])
    resolver = await build_resolver(conn, set(), {rid})
    total = entry_nutrients(receita["yield_g"] or _soma(itens), resolver, None, rid)
    porcao = None
    if receita["servings"]:
        gramas = (receita["yield_g"] or _soma(itens)) / Decimal(receita["servings"])
        porcao = {
            "grams": num(gramas),
            "nutrients": nutrients_out(entry_nutrients(gramas, resolver, None, rid)),
        }
    return {
        "id": rid,
        "scope": receita["scope"],
        "name": receita["name"],
        "yield_g": num(receita["yield_g"]),
        "servings": num(receita["servings"]),
        "instructions": receita["instructions"],
        "archived_at": receita["archived_at"],
        "items": [
            {
                "id": str(i["id"]),
                "food_id": None if i["food_id"] is None else str(i["food_id"]),
                "sub_recipe_id": None if i["sub_recipe_id"] is None else str(i["sub_recipe_id"]),
                "name": i["name"],
                "grams": num(i["grams"]),
            }
            for i in itens
        ],
        "total_grams": num(receita["yield_g"] or _soma(itens)),
        "raw_grams": num(_soma(itens)),
        "total": nutrients_out(total),
        "serving": porcao,
    }


def _soma(itens: list[dict[str, Any]]) -> Decimal:
    return sum((Decimal(i["grams"]) for i in itens), Decimal(0))


async def _grava_itens(conn, recipe_id: str, itens: list[ItemIn]) -> None:
    await conn.execute("DELETE FROM recipe_items WHERE recipe_id = $1", recipe_id)
    for pos, it in enumerate(itens):
        if (it.food_id is None) == (it.sub_recipe_id is None):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Cada item é um alimento ou uma receita, nunca os dois"
            )
        if it.sub_recipe_id == recipe_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Uma receita não entra dentro dela mesma")
        await conn.execute(
            "INSERT INTO recipe_items (recipe_id, food_id, sub_recipe_id, grams, position)"
            " VALUES ($1, $2, $3, $4, $5)",
            recipe_id,
            it.food_id,
            it.sub_recipe_id,
            it.grams,
            pos * 10,
        )


@router.get("")
async def list_recipes(
    q: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    ctx: Ctx = Depends(get_user_ctx),
) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        sql = "SELECT * FROM recipes WHERE ($1 OR archived_at IS NULL)"
        args: list[Any] = [include_archived]
        if q:
            sql += " AND name_norm LIKE '%' || norm_text($2) || '%'"
            args.append(q)
        sql += " ORDER BY name"
        achadas = rows(await conn.fetch(sql, *args))
        return [await _out(conn, r) for r in achadas]


@router.get("/{recipe_id}")
async def get_recipe(recipe_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(await conn.fetchrow("SELECT * FROM recipes WHERE id = $1", recipe_id))
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Receita não encontrada")
        return await _out(conn, r)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_recipe(body: RecipeIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        family_id = None
        if body.scope == "family":
            family_id = await conn.fetchval("SELECT family_id FROM family_members WHERE user_id = $1 LIMIT 1", ctx.user_id)
            if family_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Você não está em nenhuma família")
        async with conn.transaction():
            rid = await conn.fetchval(
                "INSERT INTO recipes (scope, family_id, user_id, name, yield_g, servings, instructions)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
                body.scope,
                family_id,
                None if body.scope == "family" else ctx.user_id,
                body.name.strip(),
                body.yield_g,
                body.servings,
                body.instructions,
            )
            await _grava_itens(conn, rid, body.items)
        return await _out(conn, row(await conn.fetchrow("SELECT * FROM recipes WHERE id = $1", rid)))


@router.patch("/{recipe_id}")
async def update_recipe(recipe_id: str, body: RecipePatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    itens = campos.pop("items", None)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        atual = row(await conn.fetchrow("SELECT * FROM recipes WHERE id = $1", recipe_id))
        if atual is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Receita não encontrada")
        async with conn.transaction():
            if campos:
                sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
                await conn.execute(
                    f"UPDATE recipes SET {sets}, updated_at = now() WHERE id = $1",
                    recipe_id,
                    *campos.values(),
                )
            if itens is not None:
                await _grava_itens(conn, recipe_id, [ItemIn(**i) for i in itens])
        return await _out(conn, row(await conn.fetchrow("SELECT * FROM recipes WHERE id = $1", recipe_id)))


@router.delete("/{recipe_id}")
async def archive_recipe(recipe_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Arquiva, não apaga: o que já foi comido continua batendo com o que foi registrado."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        usada = await conn.fetchval(
            "SELECT EXISTS (SELECT 1 FROM diary_entries WHERE recipe_id = $1)"
            " OR EXISTS (SELECT 1 FROM plan_items WHERE recipe_id = $1)"
            " OR EXISTS (SELECT 1 FROM recipe_items WHERE sub_recipe_id = $1)",
            recipe_id,
        )
        r = row(
            await conn.fetchrow(
                "UPDATE recipes SET archived_at = now(), updated_at = now()"
                " WHERE id = $1 AND archived_at IS NULL RETURNING *",
                recipe_id,
            )
        )
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Receita não encontrada ou já arquivada")
        return {"archived": True, "was_used": bool(usada)}
