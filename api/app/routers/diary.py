"""Diário: abrir o dia (aplica o dia-modelo), saldo do dia, comi / ajustar / pular / extra, água, fechar."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx
from ..motor import Entry, Nutrients, adherence, can_i_eat, day_balance, entry_nutrients
from ..services.nutrition import (
    build_resolver,
    current_targets,
    num,
    nutrients_out,
    targets_from_snapshot,
    targets_out,
)

router = APIRouter(prefix="/diary", tags=["diário"])


class OpenIn(BaseModel):
    plan_day_id: str | None = None  # None → semana-padrão do dia; "" → dia vazio


class EntryIn(BaseModel):
    slot_id: str
    food_id: str | None = None
    recipe_id: str | None = None
    planned_grams: Decimal | None = Field(default=None, ge=0)
    consumed_grams: Decimal | None = Field(default=None, ge=0)
    estimated: bool = False
    note: str | None = None
    source: str = "screen"

    @model_validator(mode="after")
    def shape(self) -> EntryIn:
        if (self.food_id is None) == (self.recipe_id is None):
            raise ValueError("informe alimento ou receita, um dos dois")
        if (self.planned_grams is None) == (self.consumed_grams is None):
            raise ValueError("informe planned_grams (planejar) ou consumed_grams (comi fora do plano)")
        return self


class AdjustIn(BaseModel):
    consumed_grams: Decimal = Field(ge=0)
    estimated: bool = False


class WaterIn(BaseModel):
    ml: int = Field(gt=0)


class CanIEatIn(BaseModel):
    food_id: str | None = None
    recipe_id: str | None = None
    grams: Decimal = Field(gt=0)


async def _day(conn, user_id: str, on: date) -> dict[str, Any] | None:
    return row(await conn.fetchrow("SELECT * FROM diary_days WHERE user_id = $1 AND date = $2", user_id, on))


async def day_out(conn, user_id: str, day: dict[str, Any]) -> dict[str, Any]:
    entries = rows(
        await conn.fetch(
            """
        SELECT e.*, coalesce(f.name, r.name) AS name
          FROM diary_entries e
          LEFT JOIN foods f ON f.id = e.food_id
          LEFT JOIN recipes r ON r.id = e.recipe_id
         WHERE e.diary_day_id = $1
         ORDER BY e.position, e.created_at
        """,
            day["id"],
        )
    )
    slots = rows(
        await conn.fetch(
            "SELECT id, name, position FROM meal_slots"
            " WHERE user_id = $1 AND archived_at IS NULL ORDER BY position, name",
            user_id,
        )
    )
    water = await conn.fetchval(
        "SELECT coalesce(sum(ml), 0) FROM water_logs WHERE user_id = $1 AND date = $2", user_id, day["date"]
    )
    resolver = await build_resolver(
        conn,
        {str(e["food_id"]) for e in entries if e["food_id"]},
        {str(e["recipe_id"]) for e in entries if e["recipe_id"]},
    )
    motor_entries = [
        Entry(
            id=str(e["id"]),
            slot_id=str(e["slot_id"]),
            status=e["status"],
            planned_grams=e["planned_grams"],
            consumed_grams=e["consumed_grams"],
            food_id=None if e["food_id"] is None else str(e["food_id"]),
            recipe_id=None if e["recipe_id"] is None else str(e["recipe_id"]),
            estimated=e["estimated"],
        )
        for e in entries
    ]
    target = targets_from_snapshot(day["target_snapshot"])
    balance = day_balance(target, motor_entries, resolver)
    done, total, pct = adherence(motor_entries)

    by_slot: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        fid = None if e["food_id"] is None else str(e["food_id"])
        rid = None if e["recipe_id"] is None else str(e["recipe_id"])
        grams = e["consumed_grams"] if e["consumed_grams"] is not None else e["planned_grams"]
        n = entry_nutrients(grams, resolver, fid, rid) if grams is not None else Nutrients()
        by_slot.setdefault(str(e["slot_id"]), []).append(
            {
                "id": str(e["id"]),
                "food_id": fid,
                "recipe_id": rid,
                "name": e["name"],
                "status": e["status"],
                "planned_grams": num(e["planned_grams"]),
                "consumed_grams": num(e["consumed_grams"]),
                "estimated": e["estimated"],
                "source": e["source"],
                "note": e["note"],
                "consumed_at": e["consumed_at"],
                "nutrients": nutrients_out(n),
            }
        )
    return {
        # O front distingue dia aberto de dia sem registro por esta chave. Sem ela, a
        # resposta de qualquer ação (comi, pulei, ajustei) voltava como "dia sem meta".
        "opened": True,
        "id": str(day["id"]),
        "date": day["date"],
        "plan_day_id": None if day["plan_day_id"] is None else str(day["plan_day_id"]),
        "closed_at": day["closed_at"],
        "notes": day["notes"],
        "target": day["target_snapshot"],
        "water_ml": int(water),
        "slots": [
            {"id": str(s["id"]), "name": s["name"], "entries": by_slot.get(str(s["id"]), [])} for s in slots
        ],
        "balance": {
            "consumed": nutrients_out(balance.consumed),
            "pending": nutrients_out(balance.pending),
            "remaining": nutrients_out(balance.remaining),
            "remaining_if_skip": nutrients_out(balance.remaining_if_skip),
            "has_estimates": balance.has_estimates,
            "signals": [
                {"nutrient": s.nutrient, "state": s.state, "delta": num(s.delta)} for s in balance.signals
            ],
        },
        "adherence": {"done": done, "planned": total, "pct": num(pct)},
    }


@router.get("/{on}")
async def get_day(on: date, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day = await _day(conn, ctx.user_id, on)
        if day is None:
            found = await current_targets(conn, ctx.user_id, on)
            return {"opened": False, "date": on, "targets": None if found is None else targets_out(found[0])}
        return await day_out(conn, ctx.user_id, day)


async def abre_dia(
    conn, user_id: str, on: date, plan_day_id: str | None = None
) -> dict[str, Any]:
    """Congela a meta vigente e aplica o dia-modelo. Usada pela tela e pelo agente.

    `plan_day_id` None significa "o da semana-padrão"; string vazia, dia sem plano.
    Levanta 409 se o dia já existe e 422 se falta perfil ou meta — as duas respostas
    que a tela e o Hermes precisam distinguir.
    """
    if await _day(conn, user_id, on) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esse dia já está aberto")
    found = await current_targets(conn, user_id, on)
    if found is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Defina perfil e meta antes de abrir o dia"
        )
    targets, _ = found
    if plan_day_id is None:
        weekday = (on.weekday() + 1) % 7  # Python: segunda = 0 → nosso: domingo = 0
        achado = await conn.fetchval(
            "SELECT plan_day_id FROM week_assignments WHERE user_id = $1 AND weekday = $2",
            user_id,
            weekday,
        )
        plan_day_id = None if achado is None else str(achado)
    else:
        plan_day_id = plan_day_id or None
    day = await conn.fetchrow(
        "INSERT INTO diary_days (user_id, date, plan_day_id, target_snapshot)"
        " VALUES ($1, $2, $3, $4) RETURNING *",
        user_id,
        on,
        plan_day_id,
        targets_out(targets),
    )
    if plan_day_id:
        await conn.execute(
            """
            INSERT INTO diary_entries (diary_day_id, user_id, slot_id, food_id, recipe_id, planned_grams,
                                       status, source, position)
            SELECT $1, $2, slot_id, food_id, recipe_id, grams, 'planned', 'template', position
              FROM plan_items WHERE plan_day_id = $3 AND grams > 0
            """,
            day["id"],
            user_id,
            plan_day_id,
        )
    return dict(day)


@router.post("/{on}/open", status_code=status.HTTP_201_CREATED)
async def open_day(on: date, body: OpenIn | None = None, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Abre o dia congelando a meta vigente e aplicando o dia-modelo (da semana-padrão ou o escolhido)."""
    body = body or OpenIn()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day = await abre_dia(conn, ctx.user_id, on, body.plan_day_id)
        return await day_out(conn, ctx.user_id, day)


@router.post("/{on}/entries", status_code=status.HTTP_201_CREATED)
async def add_entry(on: date, body: EntryIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day = await _day(conn, ctx.user_id, on)
        if day is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Abra o dia antes de registrar")
        is_extra = body.consumed_grams is not None
        await conn.execute(
            """
            INSERT INTO diary_entries (diary_day_id, user_id, slot_id, food_id, recipe_id, planned_grams,
                                       consumed_grams, status, consumed_at, source, estimated, note, position)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8::diary_status, CASE WHEN $8 = 'extra' THEN now() END,
                    $9::entry_source, $10, $11,
                    coalesce((SELECT max(position) + 10 FROM diary_entries WHERE diary_day_id = $1), 0))
            """,
            day["id"],
            ctx.user_id,
            body.slot_id,
            body.food_id,
            body.recipe_id,
            body.planned_grams,
            body.consumed_grams,
            "extra" if is_extra else "planned",
            body.source,
            body.estimated,
            body.note,
        )
        return await day_out(conn, ctx.user_id, day)


async def _set_status(conn, ctx: Ctx, entry_id: str, sql: str, *args) -> dict[str, Any]:
    day_id = await conn.fetchval(sql, entry_id, *args)
    if day_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrada não encontrada")
    day = row(await conn.fetchrow("SELECT * FROM diary_days WHERE id = $1", day_id))
    return await day_out(conn, ctx.user_id, day)


@router.post("/entries/{entry_id}/eaten")
async def mark_eaten(entry_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return await _set_status(
            conn,
            ctx,
            entry_id,
            "UPDATE diary_entries SET status = 'eaten_as_planned', consumed_grams = planned_grams,"
            " consumed_at = now(), estimated = false"
            " WHERE id = $1 AND planned_grams IS NOT NULL RETURNING diary_day_id",
        )


@router.post("/entries/{entry_id}/adjust")
async def adjust(entry_id: str, body: AdjustIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return await _set_status(
            conn,
            ctx,
            entry_id,
            "UPDATE diary_entries"
            " SET status = (CASE WHEN planned_grams IS NULL THEN 'extra' ELSE 'adjusted' END)::diary_status,"
            " consumed_grams = $2, consumed_at = coalesce(consumed_at, now()), estimated = $3"
            " WHERE id = $1 RETURNING diary_day_id",
            body.consumed_grams,
            body.estimated,
        )


@router.post("/entries/{entry_id}/skip")
async def skip(entry_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return await _set_status(
            conn,
            ctx,
            entry_id,
            "UPDATE diary_entries SET status = 'skipped', consumed_grams = NULL, consumed_at = NULL"
            " WHERE id = $1 AND planned_grams IS NOT NULL RETURNING diary_day_id",
        )


@router.post("/entries/{entry_id}/reset")
async def reset(entry_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return await _set_status(
            conn,
            ctx,
            entry_id,
            "UPDATE diary_entries"
            " SET status = 'planned', consumed_grams = NULL, consumed_at = NULL, estimated = false"
            " WHERE id = $1 AND planned_grams IS NOT NULL RETURNING diary_day_id",
        )


@router.delete("/entries/{entry_id}")
async def delete_entry(entry_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return await _set_status(
            conn, ctx, entry_id, "DELETE FROM diary_entries WHERE id = $1 RETURNING diary_day_id"
        )


@router.post("/{on}/water")
async def add_water(on: date, body: WaterIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        await conn.execute(
            "INSERT INTO water_logs (user_id, date, ml) VALUES ($1, $2, $3)", ctx.user_id, on, body.ml
        )
        total = await conn.fetchval(
            "SELECT coalesce(sum(ml), 0) FROM water_logs WHERE user_id = $1 AND date = $2", ctx.user_id, on
        )
    return {"date": on, "water_ml": int(total)}


@router.post("/{on}/close")
async def close_day(on: date, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day = await _day(conn, ctx.user_id, on)
        if day is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dia não aberto")
        out = await day_out(conn, ctx.user_id, day)
        if out["balance"]["has_estimates"]:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Há entradas estimadas (foto sem quantidade); confirme antes de fechar",
            )
        await conn.execute("UPDATE diary_days SET closed_at = now() WHERE id = $1", day["id"])
        day["closed_at"] = await conn.fetchval("SELECT closed_at FROM diary_days WHERE id = $1", day["id"])
        return await day_out(conn, ctx.user_id, day)


@router.post("/{on}/can-i-eat")
async def can_eat(on: date, body: CanIEatIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """ "Cabe?": o que sobraria do dia (sem contar o que ainda está previsto) se comesse isso agora."""
    if (body.food_id is None) == (body.recipe_id is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "informe alimento ou receita, um dos dois")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day = await _day(conn, ctx.user_id, on)
        if day is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Abra o dia primeiro")
        out = await day_out(conn, ctx.user_id, day)
        resolver = await build_resolver(
            conn, {body.food_id} if body.food_id else set(), {body.recipe_id} if body.recipe_id else set()
        )
        extra = entry_nutrients(body.grams, resolver, body.food_id, body.recipe_id)
        entries = rows(await conn.fetch("SELECT * FROM diary_entries WHERE diary_day_id = $1", day["id"]))
        full = await build_resolver(
            conn,
            {str(e["food_id"]) for e in entries if e["food_id"]},
            {str(e["recipe_id"]) for e in entries if e["recipe_id"]},
        )
        motor_entries = [
            Entry(
                id=str(e["id"]),
                slot_id=str(e["slot_id"]),
                status=e["status"],
                planned_grams=e["planned_grams"],
                consumed_grams=e["consumed_grams"],
                food_id=None if e["food_id"] is None else str(e["food_id"]),
                recipe_id=None if e["recipe_id"] is None else str(e["recipe_id"]),
                estimated=e["estimated"],
            )
            for e in entries
        ]
        balance = day_balance(targets_from_snapshot(day["target_snapshot"]), motor_entries, full)
    fits, after = can_i_eat(balance, extra)
    return {"fits": fits, "extra": nutrients_out(extra), "after": nutrients_out(after), "date": out["date"]}
