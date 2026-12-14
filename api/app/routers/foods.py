"""Alimentos em três camadas (pessoal, casa, base) na mesma busca; porções caseiras."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx
from ..motor import equivalent_grams
from ..services.nutrition import food_from_row, num, nutrients_out

router = APIRouter(prefix="/foods", tags=["alimentos"])

FOOD_COLS = (
    "id, scope, family_id, user_id, source, external_id, name, brand, state, category, group_id,"
    " kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, yield_factor, price_per_kg, barcode,"
    " notes, archived_at"
)


class PortionIn(BaseModel):
    label: str
    grams: Decimal = Field(gt=0)


FoodState = Literal["raw", "cooked", "dry", "powder", "other"]


class FoodIn(BaseModel):
    scope: Literal["user", "family"] = "user"
    name: str = Field(min_length=1)
    brand: str | None = None
    state: Literal["raw", "cooked", "dry", "powder", "other"] = "other"
    category: str | None = None
    group_id: str | None = None
    kcal: Decimal = Field(ge=0)
    carb_g: Decimal = Field(ge=0)
    protein_g: Decimal = Field(ge=0)
    fat_g: Decimal = Field(ge=0)
    fiber_g: Decimal | None = Field(default=None, ge=0)
    sodium_mg: Decimal | None = Field(default=None, ge=0)
    yield_factor: Decimal | None = Field(default=None, gt=0)
    price_per_kg: Decimal | None = Field(default=None, ge=0)
    barcode: str | None = None
    notes: str | None = None
    portions: list[PortionIn] = []


class FoodPatch(BaseModel):
    """Só o que vier no corpo é alterado (campos ausentes ficam como estão)."""

    name: str | None = Field(default=None, min_length=1)
    brand: str | None = None
    state: FoodState | None = None
    category: str | None = None
    group_id: str | None = None
    kcal: Decimal | None = Field(default=None, ge=0)
    carb_g: Decimal | None = Field(default=None, ge=0)
    protein_g: Decimal | None = Field(default=None, ge=0)
    fat_g: Decimal | None = Field(default=None, ge=0)
    fiber_g: Decimal | None = Field(default=None, ge=0)
    sodium_mg: Decimal | None = Field(default=None, ge=0)
    yield_factor: Decimal | None = Field(default=None, gt=0)
    price_per_kg: Decimal | None = Field(default=None, ge=0)
    barcode: str | None = None
    notes: str | None = None
    portions: list[PortionIn] | None = None


PATCHABLE = {
    "name": "",
    "brand": "",
    "state": "::food_state",
    "category": "",
    "group_id": "::uuid",
    "kcal": "",
    "carb_g": "",
    "protein_g": "",
    "fat_g": "",
    "fiber_g": "",
    "sodium_mg": "",
    "yield_factor": "",
    "price_per_kg": "",
    "barcode": "",
    "notes": "",
}


def food_out(r: dict[str, Any], portions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    out = dict(r)
    for k in ("id", "family_id", "user_id", "group_id"):
        if out.get(k) is not None:
            out[k] = str(out[k])
    for k in ("kcal", "carb_g", "protein_g", "fat_g", "fiber_g", "sodium_mg", "price_per_kg"):
        out[k] = num(out.get(k), Decimal("0.01"))
    out["yield_factor"] = num(out.get("yield_factor"), Decimal("0.001"))
    if portions is not None:
        out["portions"] = [
            {"id": str(p["id"]), "label": p["label"], "grams": num(p["grams"])} for p in portions
        ]
    return out


@router.get("")
async def search(
    q: str = Query(default="", max_length=80),
    limit: int = Query(default=30, ge=1, le=100),
    ctx: Ctx = Depends(get_user_ctx),
) -> list[dict[str, Any]]:
    """Busca sem acento nas três camadas: primeiro os meus, depois a casa, depois a base.

    Cada palavra da busca precisa aparecer no nome, em qualquer ordem ("frango peito" acha
    "Frango, peito, sem pele, grelhado"). Quem começa pelo texto digitado vem antes.
    """
    words = q.strip().split()
    params: list[Any] = [f"%{w}%" for w in words]
    where = " AND ".join(f"name_norm LIKE norm_text(${i + 1})" for i in range(len(words))) or "true"
    params.append(f"{q.strip()}%")
    params.append(limit)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        found = rows(
            await conn.fetch(
                f"""
            SELECT {FOOD_COLS}
              FROM foods
             WHERE archived_at IS NULL AND {where}
             ORDER BY CASE scope WHEN 'user' THEN 0 WHEN 'family' THEN 1 ELSE 2 END,
                      (name_norm LIKE norm_text(${len(params) - 1})) DESC, name
             LIMIT ${len(params)}
            """,
                *params,
            )
        )
    return [food_out(r) for r in found]


@router.get("/groups")
async def list_groups(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    """Grupos de substituição, com o macro que a troca preserva. Declarado antes de /{food_id}."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        found = rows(
            await conn.fetch(
                "SELECT id, slug, name, reference_macro, position FROM food_groups ORDER BY position, name"
            )
        )
    return [{**g, "id": str(g["id"])} for g in found]


@router.get("/{food_id}")
async def get_food(food_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(await conn.fetchrow(f"SELECT {FOOD_COLS} FROM foods WHERE id = $1", food_id))
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Alimento não encontrado")
        portions = rows(
            await conn.fetch(
                "SELECT id, label, grams FROM food_portions WHERE food_id = $1 ORDER BY position, label",
                food_id,
            )
        )
    return food_out(r, portions)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_food(body: FoodIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        family_id = None
        if body.scope == "family":
            family_id = await conn.fetchval(
                "SELECT family_id FROM family_members WHERE user_id = $1 LIMIT 1", ctx.user_id
            )
            if family_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Você não faz parte de uma casa")
        r = await conn.fetchrow(
            f"""
            INSERT INTO foods (scope, family_id, user_id, source, name, brand, state, category, group_id,
                               kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, yield_factor, price_per_kg,
                               barcode, notes)
            VALUES ($1::food_scope, $2, $3, 'custom', $4, $5, $6::food_state, $7, $8,
                    $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
            RETURNING {FOOD_COLS}
            """,
            body.scope,
            family_id,
            ctx.user_id if body.scope == "user" else None,
            body.name,
            body.brand,
            body.state,
            body.category,
            body.group_id,
            body.kcal,
            body.carb_g,
            body.protein_g,
            body.fat_g,
            body.fiber_g,
            body.sodium_mg,
            body.yield_factor,
            body.price_per_kg,
            body.barcode,
            body.notes,
        )
        portions = []
        for pos, p in enumerate(body.portions):
            pr = await conn.fetchrow(
                "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, $2, $3, $4)"
                " RETURNING id, label, grams",
                r["id"],
                p.label,
                p.grams,
                pos * 10,
            )
            portions.append(dict(pr))
    return food_out(dict(r), portions)


@router.get("/{food_id}/substitutes")
async def substitutes(
    food_id: str,
    grams: Decimal = Query(gt=0),
    limit: int = Query(default=12, ge=1, le=50),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    """Trocar por…: mantém o macro de referência do grupo e devolve o delta dos outros.

    Regra determinística (plano, 6.4): gramas do candidato = gramas × (macro do item ÷ macro do
    candidato). Candidato sem o macro de referência fica de fora, não vira zero.
    """
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        base = row(await conn.fetchrow(f"SELECT {FOOD_COLS} FROM foods WHERE id = $1", food_id))
        if base is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Alimento não encontrado")
        if base["group_id"] is None:
            return {"food": food_out(base), "group": None, "items": []}
        group = row(
            await conn.fetchrow(
                "SELECT id, slug, name, reference_macro FROM food_groups WHERE id = $1",
                base["group_id"],
            )
        )
        candidates = rows(
            await conn.fetch(
                f"SELECT {FOOD_COLS} FROM foods"
                " WHERE group_id = $1 AND id <> $2 AND archived_at IS NULL"
                " ORDER BY CASE scope WHEN 'user' THEN 0 WHEN 'family' THEN 1 ELSE 2 END, name"
                " LIMIT $3",
                base["group_id"],
                food_id,
                limit,
            )
        )
    source = food_from_row(base)
    items = []
    for c in candidates:
        try:
            swap = equivalent_grams(source, grams, food_from_row(c), group["reference_macro"])
        except ValueError:
            continue  # candidato sem o macro de referência
        items.append(
            {
                "food": food_out(c),
                "grams": num(swap.grams),
                "delta": nutrients_out(swap.delta),
                "same_group": swap.same_group,
            }
        )
    return {
        "food": food_out(base),
        "grams": num(grams),
        "group": {**group, "id": str(group["id"])},
        "items": items,
    }


@router.patch("/{food_id}")
async def update_food(food_id: str, body: FoodPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Edita alimento das camadas casa e pessoal. A base (global) é semente: não se edita."""
    data = body.model_dump(exclude_unset=True)
    new_portions = data.pop("portions", None)
    sets: list[str] = []
    params: list[Any] = []
    for key, cast in PATCHABLE.items():
        if key not in data:
            continue
        params.append(data[key])
        sets.append(f"{key} = ${len(params)}{cast}")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        if sets:
            params.append(food_id)
            r = row(
                await conn.fetchrow(
                    f"UPDATE foods SET {', '.join(sets)} WHERE id = ${len(params)} AND scope <> 'global'"
                    f" RETURNING {FOOD_COLS}",
                    *params,
                )
            )
        else:
            r = row(
                await conn.fetchrow(
                    f"SELECT {FOOD_COLS} FROM foods WHERE id = $1 AND scope <> 'global'", food_id
                )
            )
        if r is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Alimento não encontrado, ou é da base e não se edita"
            )
        if new_portions is not None:
            await conn.execute("DELETE FROM food_portions WHERE food_id = $1", food_id)
            for pos, p in enumerate(new_portions):
                await conn.execute(
                    "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, $2, $3, $4)",
                    food_id,
                    p["label"],
                    p["grams"],
                    pos * 10,
                )
        portions = rows(
            await conn.fetch(
                "SELECT id, label, grams FROM food_portions WHERE food_id = $1 ORDER BY position, label",
                food_id,
            )
        )
    return food_out(r, portions)


@router.delete("/{food_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def archive_food(food_id: str, ctx: Ctx = Depends(get_user_ctx)) -> Response:
    """Arquiva (não apaga: o diário antigo continua apontando para ele)."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        tag = await conn.execute(
            "UPDATE foods SET archived_at = now()"
            " WHERE id = $1 AND scope <> 'global' AND archived_at IS NULL",
            food_id,
        )
    if tag != "UPDATE 1":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alimento não encontrado ou não é seu")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
