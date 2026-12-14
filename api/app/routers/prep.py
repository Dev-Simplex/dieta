"""Preparo e compras: a semana antes de ela começar.

A lista nasce da **semana-padrão × dias × pessoas**: soma o que os dias-modelo pedem
de cada alimento e devolve quanto cozinhar. `grams_raw = grams_cooked ÷ yield_factor`
— arroz cru rende mais depois de cozido, carne rende menos, e quem vai à feira
precisa do peso cru, não do peso do prato.

Alimento sem `yield_factor` fica com cru = cozido e **marcado**: melhor dizer "não
sei o rendimento deste" do que multiplicar por um palpite.
"""

from __future__ import annotations

import datetime
import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx, today_local
from ..services.nutrition import num

router = APIRouter(prefix="/prep", tags=["preparo"])


class GerarIn(BaseModel):
    week_start: datetime.date | None = None
    days: int = Field(default=7, ge=1, le=14)
    people: list[str] = Field(default_factory=list)  # ids; vazio = só eu
    shared: bool = False  # lista da casa (todos os membros da família)


class ItemPatch(BaseModel):
    done: bool | None = None
    storage: str | None = None
    packages: int | None = Field(default=None, ge=0, le=99)


class CompraIn(BaseModel):
    free_text: str | None = None
    food_id: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    price: Decimal | None = None


class CompraPatch(BaseModel):
    checked: bool | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    price: Decimal | None = None


def _segunda(d: date) -> date:
    return d - timedelta(days=d.weekday())


async def _plano_out(conn, p: dict[str, Any]) -> dict[str, Any]:
    itens = rows(
        await conn.fetch(
            "SELECT i.*, f.name, f.yield_factor FROM prep_items i JOIN foods f ON f.id = i.food_id"
            " WHERE i.prep_plan_id = $1 ORDER BY f.name",
            p["id"],
        )
    )
    compras = rows(
        await conn.fetch(
            "SELECT s.*, f.name AS food_name FROM shopping_items s LEFT JOIN foods f ON f.id = s.food_id"
            " WHERE s.prep_plan_id = $1 ORDER BY coalesce(f.name, s.free_text)",
            p["id"],
        )
    )
    return {
        "id": str(p["id"]),
        "week_start": p["week_start"],
        "generated_from": p["generated_from"],
        "items": [
            {
                "id": str(i["id"]),
                "food_id": str(i["food_id"]),
                "name": i["name"],
                "grams_cooked": num(i["grams_cooked"]),
                "grams_raw": num(i["grams_raw"]),
                "yield_known": i["yield_factor"] is not None,
                "packages": i["packages"],
                "storage": i["storage"],
                "done": i["done"],
            }
            for i in itens
        ],
        "shopping": [
            {
                "id": str(s["id"]),
                "food_id": None if s["food_id"] is None else str(s["food_id"]),
                "name": s["food_name"] or s["free_text"],
                "quantity": num(s["quantity"]),
                "unit": s["unit"],
                "price": num(s["price"]),
                "checked": s["checked"],
            }
            for s in compras
        ],
        "total_price": num(sum((Decimal(s["price"]) for s in compras if s["price"] is not None), Decimal(0))),
    }


@router.get("")
async def list_plans(
    n: int = Query(default=8, ge=1, le=52),
    ctx: Ctx = Depends(get_user_ctx),
) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achados = rows(
            await conn.fetch("SELECT * FROM prep_plans ORDER BY week_start DESC LIMIT $1", n)
        )
        return [await _plano_out(conn, p) for p in achados]


@router.get("/current")
async def current_plan(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any] | None:
    """O plano da semana de hoje, se existir."""
    semana = _segunda(today_local())
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        p = row(await conn.fetchrow("SELECT * FROM prep_plans WHERE week_start = $1 LIMIT 1", semana))
        return None if p is None else await _plano_out(conn, p)


@router.post("", status_code=status.HTTP_201_CREATED)
async def gerar(body: GerarIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Gera (ou regera) o plano da semana a partir da semana-padrão de cada pessoa."""
    semana = body.week_start or _segunda(today_local())
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        pessoas = [ctx.user_id]
        family_id = None
        if body.shared:
            family_id = await conn.fetchval(
                "SELECT family_id FROM family_members WHERE user_id = $1 LIMIT 1", ctx.user_id
            )
            if family_id:
                pessoas = [
                    str(r["user_id"])
                    for r in rows(
                        await conn.fetch("SELECT user_id FROM family_members WHERE family_id = $1", family_id)
                    )
                ]
        pessoas = list(dict.fromkeys(pessoas + body.people))

        # quantos dias cada dia-modelo aparece na semana de cada pessoa
        precisa: dict[str, dict[str, Any]] = {}
        usados: dict[str, list[str]] = {}
        for pid in pessoas:
            atribuicoes = rows(
                await conn.fetch(
                    "SELECT weekday, plan_day_id FROM week_assignments WHERE user_id = $1", pid
                )
            )
            if not atribuicoes:
                continue
            vezes: dict[str, int] = {}
            for i in range(body.days):
                wd = (semana + timedelta(days=i)).weekday()
                # no banco domingo é 0; o Python usa segunda = 0
                chave = (wd + 1) % 7
                achou = next((a for a in atribuicoes if a["weekday"] == chave and a["plan_day_id"]), None)
                if achou:
                    vezes[str(achou["plan_day_id"])] = vezes.get(str(achou["plan_day_id"]), 0) + 1
            usados[pid] = list(vezes)
            for plan_day_id, n_vezes in vezes.items():
                itens = rows(
                    await conn.fetch(
                        "SELECT food_id, sum(grams) AS g FROM plan_items"
                        " WHERE plan_day_id = $1 AND food_id IS NOT NULL GROUP BY food_id",
                        plan_day_id,
                    )
                )
                for it in itens:
                    fid = str(it["food_id"])
                    alvo = precisa.setdefault(fid, {"grams_cooked": Decimal(0)})
                    alvo["grams_cooked"] += Decimal(it["g"]) * n_vezes

        if not precisa:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Nada a preparar: monte a semana-padrão em Plano antes de gerar a lista",
            )

        info = {
            str(r["id"]): r
            for r in rows(
                await conn.fetch(
                    "SELECT id, yield_factor, state FROM foods WHERE id = ANY($1::uuid[])", list(precisa)
                )
            )
        }

        async with conn.transaction():
            antigo = await conn.fetchval(
                "SELECT id FROM prep_plans WHERE week_start = $1 AND user_id = $2", semana, ctx.user_id
            )
            if antigo:
                await conn.execute("DELETE FROM prep_plans WHERE id = $1", antigo)
            pid_plano = await conn.fetchval(
                "INSERT INTO prep_plans (user_id, family_id, week_start, generated_from)"
                " VALUES ($1, $2, $3, $4::jsonb) RETURNING id",
                ctx.user_id,
                family_id,
                semana,
                json.dumps({"people": pessoas, "days": body.days, "plan_days": usados}),
            )
            for fid, dados in precisa.items():
                f = info.get(fid) or {}
                fator = f.get("yield_factor")
                cozido = dados["grams_cooked"]
                cru = cozido if fator is None else (cozido / Decimal(fator))
                # Só vai para a lista de cozinhar o que se cozinha: alimento com estado
                # "cozido" ou com fator de rendimento. Whey, castanha e fruta não se
                # preparam — misturá-los na lista do domingo é ruído.
                if f.get("state") == "cooked" or fator is not None:
                    await conn.execute(
                        "INSERT INTO prep_items (prep_plan_id, food_id, grams_cooked, grams_raw, storage)"
                        " VALUES ($1, $2, $3, $4, $5)",
                        pid_plano,
                        fid,
                        cozido,
                        cru,
                        "freezer" if cozido > 1000 else "fridge",
                    )
                await conn.execute(
                    "INSERT INTO shopping_items (prep_plan_id, food_id, quantity, unit)"
                    " VALUES ($1, $2, $3, 'g')",
                    pid_plano,
                    fid,
                    cru,
                )
        p = row(await conn.fetchrow("SELECT * FROM prep_plans WHERE id = $1", pid_plano))
        return await _plano_out(conn, p)


@router.patch("/items/{item_id}")
async def update_item(item_id: str, body: ItemPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nada para mudar")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        p_id = await conn.fetchval("SELECT prep_plan_id FROM prep_items WHERE id = $1", item_id)
        if p_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item não encontrado")
        sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
        await conn.execute(f"UPDATE prep_items SET {sets} WHERE id = $1", item_id, *campos.values())
        return await _plano_out(conn, row(await conn.fetchrow("SELECT * FROM prep_plans WHERE id = $1", p_id)))


@router.post("/{plan_id}/shopping", status_code=status.HTTP_201_CREATED)
async def add_shopping(plan_id: str, body: CompraIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Item avulso da feira: sabão, café, o que não vem do plano."""
    if not body.free_text and not body.food_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escreva o nome ou escolha um alimento")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        await conn.execute(
            "INSERT INTO shopping_items (prep_plan_id, food_id, free_text, quantity, unit, price)"
            " VALUES ($1, $2, $3, $4, $5, $6)",
            plan_id,
            body.food_id,
            body.free_text,
            body.quantity,
            body.unit,
            body.price,
        )
        return await _plano_out(conn, row(await conn.fetchrow("SELECT * FROM prep_plans WHERE id = $1", plan_id)))


@router.patch("/shopping/{item_id}")
async def update_shopping(item_id: str, body: CompraPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nada para mudar")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        p_id = await conn.fetchval("SELECT prep_plan_id FROM shopping_items WHERE id = $1", item_id)
        if p_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item não encontrado")
        sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
        await conn.execute(f"UPDATE shopping_items SET {sets} WHERE id = $1", item_id, *campos.values())
        return await _plano_out(conn, row(await conn.fetchrow("SELECT * FROM prep_plans WHERE id = $1", p_id)))


@router.delete("/shopping/{item_id}")
async def delete_shopping(item_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        p_id = await conn.fetchval("SELECT prep_plan_id FROM shopping_items WHERE id = $1", item_id)
        if p_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item não encontrado")
        await conn.execute("DELETE FROM shopping_items WHERE id = $1", item_id)
        return await _plano_out(conn, row(await conn.fetchrow("SELECT * FROM prep_plans WHERE id = $1", p_id)))
