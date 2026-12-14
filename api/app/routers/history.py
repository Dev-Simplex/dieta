"""Histórico de dias: consumido × meta por dia (o "histórico de consumo" da tela Hoje)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query

from ..db import rows, user_conn
from ..deps import Ctx, get_user_ctx, today_local
from ..motor import Entry, day_balance
from ..services.nutrition import build_resolver, num, targets_from_snapshot

router = APIRouter(prefix="/history", tags=["histórico"])


@router.get("/days")
async def days(
    n: int = Query(default=7, ge=1, le=90),
    until: date | None = Query(default=None),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    """Os últimos `n` dias terminando em `until` (hoje por padrão). Dia não aberto vem com consumed = null."""
    end = until or today_local()
    start = end - timedelta(days=n - 1)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        day_rows = rows(
            await conn.fetch(
                "SELECT id, date, target_snapshot, closed_at FROM diary_days"
                " WHERE user_id = $1 AND date BETWEEN $2 AND $3 ORDER BY date",
                ctx.user_id,
                start,
                end,
            )
        )
        entries = rows(
            await conn.fetch(
                "SELECT e.* FROM diary_entries e JOIN diary_days d ON d.id = e.diary_day_id"
                " WHERE d.user_id = $1 AND d.date BETWEEN $2 AND $3",
                ctx.user_id,
                start,
                end,
            )
        )
        resolver = await build_resolver(
            conn,
            {str(e["food_id"]) for e in entries if e["food_id"]},
            {str(e["recipe_id"]) for e in entries if e["recipe_id"]},
        )
    by_day: dict[str, list[Entry]] = {}
    for e in entries:
        by_day.setdefault(str(e["diary_day_id"]), []).append(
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
        )
    opened = {d["date"]: d for d in day_rows}
    out = []
    for i in range(n):
        on = start + timedelta(days=i)
        d = opened.get(on)
        if d is None:
            out.append(
                {"date": on, "opened": False, "consumed_kcal": None, "target_kcal": None, "closed": False}
            )
            continue
        target = targets_from_snapshot(d["target_snapshot"])
        balance = day_balance(target, by_day.get(str(d["id"]), []), resolver)
        out.append(
            {
                "date": on,
                "opened": True,
                "consumed_kcal": num(balance.consumed.kcal),
                "pending_kcal": num(balance.pending.kcal),
                "target_kcal": num(target.kcal),
                "closed": d["closed_at"] is not None,
                "has_estimates": balance.has_estimates,
            }
        )
    return {"from": start, "until": end, "days": out}
