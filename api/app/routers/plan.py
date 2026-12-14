"""Dias-modelo, seus itens por faixa (com totais do motor) e semana-padrão."""

from __future__ import annotations

from datetime import time
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, model_validator

from ..db import rows, user_conn
from ..deps import Ctx, get_user_ctx
from ..motor import Nutrients, entry_nutrients
from ..services.nutrition import build_resolver, num, nutrients_out

router = APIRouter(prefix="/plan", tags=["plano"])


class PlanItemIn(BaseModel):
    slot_id: str
    food_id: str | None = None
    recipe_id: str | None = None
    grams: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def one_target(self) -> PlanItemIn:
        if (self.food_id is None) == (self.recipe_id is None):
            raise ValueError("informe alimento ou receita, um dos dois")
        return self


class PlanDayIn(BaseModel):
    name: str = Field(min_length=1)
    notes: str | None = None


class SlotIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    position: int = 0
    default_time: time | None = None


class SlotPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    position: int | None = None
    default_time: time | None = None


class WeekIn(BaseModel):
    assignments: dict[int, str | None]  # weekday 0..6 → plan_day_id


async def _slots(conn, user_id: str) -> list[dict[str, Any]]:
    return rows(
        await conn.fetch(
            "SELECT id, name, position, default_time FROM meal_slots"
            " WHERE user_id = $1 AND archived_at IS NULL ORDER BY position, name",
            user_id,
        )
    )


async def plan_day_out(conn, user_id: str, day: dict[str, Any]) -> dict[str, Any]:
    items = rows(
        await conn.fetch(
            """
        SELECT i.id, i.slot_id, i.food_id, i.recipe_id, i.grams, i.position,
               coalesce(f.name, r.name) AS name
          FROM plan_items i
          LEFT JOIN foods f ON f.id = i.food_id
          LEFT JOIN recipes r ON r.id = i.recipe_id
         WHERE i.plan_day_id = $1
         ORDER BY i.position
        """,
            day["id"],
        )
    )
    resolver = await build_resolver(
        conn,
        {str(i["food_id"]) for i in items if i["food_id"]},
        {str(i["recipe_id"]) for i in items if i["recipe_id"]},
    )
    slots = await _slots(conn, user_id)
    by_slot: dict[str, list[dict[str, Any]]] = {str(s["id"]): [] for s in slots}
    day_total = Nutrients()
    for i in items:
        n = entry_nutrients(
            i["grams"],
            resolver,
            None if i["food_id"] is None else str(i["food_id"]),
            None if i["recipe_id"] is None else str(i["recipe_id"]),
        )
        day_total = day_total + n
        by_slot.setdefault(str(i["slot_id"]), []).append(
            {
                "id": str(i["id"]),
                "food_id": None if i["food_id"] is None else str(i["food_id"]),
                "recipe_id": None if i["recipe_id"] is None else str(i["recipe_id"]),
                "name": i["name"],
                "grams": num(i["grams"]),
                "nutrients": nutrients_out(n),
                "_n": n,
            }
        )
    slots_out = []
    for s in slots:
        entries = by_slot.get(str(s["id"]), [])
        total = Nutrients.total([e.pop("_n") for e in entries])
        slots_out.append(
            {"id": str(s["id"]), "name": s["name"], "items": entries, "total": nutrients_out(total)}
        )
    return {
        "id": str(day["id"]),
        "name": day["name"],
        "notes": day["notes"],
        "slots": slots_out,
        "total": nutrients_out(day_total),
    }


@router.get("/slots")
async def list_slots(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        slots = await _slots(conn, ctx.user_id)
    return [{**s, "id": str(s["id"])} for s in slots]


@router.post("/slots", status_code=status.HTTP_201_CREATED)
async def create_slot(body: SlotIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Cria a faixa de refeição. Repetir o mesmo nome revive a que estava arquivada em vez de duplicar."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = await conn.fetchrow(
            "INSERT INTO meal_slots (user_id, name, position, default_time) VALUES ($1, $2, $3, $4)"
            " ON CONFLICT (user_id, name) DO UPDATE SET position = EXCLUDED.position,"
            " default_time = EXCLUDED.default_time, archived_at = NULL"
            " RETURNING id, name, position, default_time",
            ctx.user_id,
            body.name.strip(),
            body.position,
            body.default_time,
        )
    return {**dict(r), "id": str(r["id"])}


@router.patch("/slots/{slot_id}")
async def update_slot(slot_id: str, body: SlotPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    sets: list[str] = []
    params: list[Any] = []
    for key in ("name", "position", "default_time"):
        if key not in data:
            continue
        params.append(data[key].strip() if key == "name" and data[key] else data[key])
        sets.append(f"{key} = ${len(params)}")
    if not sets:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nada para mudar")
    params.append(slot_id)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = await conn.fetchrow(
            f"UPDATE meal_slots SET {', '.join(sets)} WHERE id = ${len(params)}"
            " RETURNING id, name, position, default_time",
            *params,
        )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Refeição não encontrada")
    return {**dict(r), "id": str(r["id"])}


@router.delete("/slots/{slot_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def archive_slot(slot_id: str, ctx: Ctx = Depends(get_user_ctx)) -> Response:
    """Arquiva a faixa. Recusa quando já tem registro, porque some da tela e levaria o histórico junto."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        used = await conn.fetchval(
            "SELECT EXISTS (SELECT 1 FROM diary_entries WHERE slot_id = $1)"
            " OR EXISTS (SELECT 1 FROM plan_items WHERE slot_id = $1)",
            slot_id,
        )
        if used:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Essa refeição já tem registro ou está num dia-modelo. Renomeie em vez de tirar.",
            )
        tag = await conn.execute(
            "UPDATE meal_slots SET archived_at = now() WHERE id = $1 AND archived_at IS NULL", slot_id
        )
    if tag != "UPDATE 1":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Refeição não encontrada")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/days")
async def list_days(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        days = rows(
            await conn.fetch(
                "SELECT id, name, notes FROM plan_days"
                " WHERE user_id = $1 AND archived_at IS NULL ORDER BY name",
                ctx.user_id,
            )
        )
        return [await plan_day_out(conn, ctx.user_id, d) for d in days]


@router.post("/days", status_code=status.HTTP_201_CREATED)
async def create_day(body: PlanDayIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        try:
            d = await conn.fetchrow(
                "INSERT INTO plan_days (user_id, name, notes) VALUES ($1, $2, $3) RETURNING id, name, notes",
                ctx.user_id,
                body.name,
                body.notes,
            )
        except Exception as e:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Já existe um dia-modelo com esse nome"
            ) from e
        return await plan_day_out(conn, ctx.user_id, dict(d))


@router.put("/days/{day_id}/items")
async def replace_items(
    day_id: str, items: list[PlanItemIn], ctx: Ctx = Depends(get_user_ctx)
) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        d = await conn.fetchrow("SELECT id, name, notes FROM plan_days WHERE id = $1", day_id)
        if d is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dia-modelo não encontrado")
        await conn.execute("DELETE FROM plan_items WHERE plan_day_id = $1", day_id)
        for pos, it in enumerate(items):
            await conn.execute(
                "INSERT INTO plan_items (plan_day_id, user_id, slot_id, food_id, recipe_id, grams, position)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7)",
                day_id,
                ctx.user_id,
                it.slot_id,
                it.food_id,
                it.recipe_id,
                it.grams,
                pos * 10,
            )
        return await plan_day_out(conn, ctx.user_id, dict(d))


@router.get("/week")
async def get_week(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        found = rows(
            await conn.fetch(
                "SELECT w.weekday, w.plan_day_id, p.name FROM week_assignments w"
                " JOIN plan_days p ON p.id = w.plan_day_id"
                " WHERE w.user_id = $1",
                ctx.user_id,
            )
        )
    by_day = {r["weekday"]: {"plan_day_id": str(r["plan_day_id"]), "name": r["name"]} for r in found}
    return {"assignments": {wd: by_day.get(wd) for wd in range(7)}}


@router.put("/week")
async def put_week(body: WeekIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        for wd, pid in body.assignments.items():
            if not 0 <= wd <= 6:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, "weekday deve ir de 0 (domingo) a 6"
                )
            if pid is None:
                await conn.execute(
                    "DELETE FROM week_assignments WHERE user_id = $1 AND weekday = $2", ctx.user_id, wd
                )
            else:
                await conn.execute(
                    "INSERT INTO week_assignments (user_id, weekday, plan_day_id) VALUES ($1, $2, $3)"
                    " ON CONFLICT (user_id, weekday) DO UPDATE SET plan_day_id = EXCLUDED.plan_day_id",
                    ctx.user_id,
                    wd,
                    pid,
                )
    return await get_week(ctx)
