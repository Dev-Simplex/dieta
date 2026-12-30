"""Read-only Copiloto summary for the signed-in person."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends

from ..db import user_conn
from ..deps import Ctx, get_user_ctx, today_for_user
from ..motor.copilot import TrainingSet, period_bounds, summarize
from ..motor.types import WorkoutSet
from ..services.nutrition import TWO_DP, num
from .training_calendar import _days

router = APIRouter(prefix="/copilot", tags=["treino"])


@router.get("/summary")
async def summary(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        windows = period_bounds(today)
        earliest = min(window.previous_start for window in windows.values())
        calendar_days = await _days(conn, ctx.user_id, earliest, today, today)
        set_rows = await conn.fetch(
            "SELECT w.date, s.exercise_id, e.name, s.set_no, s.reps, s.load_kg, s.done, s.is_warmup"
            " FROM workout_sets s JOIN workouts w ON w.id = s.workout_id AND w.user_id = s.user_id"
            " JOIN exercises e ON e.id = s.exercise_id"
            " WHERE w.user_id = $1 AND s.user_id = $1 AND w.date <= $2 AND s.done AND NOT s.is_warmup",
            ctx.user_id,
            today,
        )
        diary_rows = await conn.fetch(
            "SELECT DISTINCT d.date FROM diary_days d JOIN diary_entries e"
            " ON e.diary_day_id = d.id AND e.user_id = d.user_id"
            " WHERE d.user_id = $1 AND d.date BETWEEN $2 AND $3"
            " AND e.status IN ('eaten_as_planned', 'adjusted', 'extra') AND e.consumed_grams > 0",
            ctx.user_id,
            earliest,
            today,
        )
        activity_state = await conn.fetchrow(
            "SELECT EXISTS(SELECT 1 FROM workouts WHERE user_id = $1 AND date = $2"
            " AND ended_at IS NULL) AS open_today,"
            " (EXISTS(SELECT 1 FROM training_attendance WHERE user_id = $1 AND date <= $2)"
            " OR EXISTS(SELECT 1 FROM workouts w WHERE w.user_id = $1 AND w.date <= $2"
            " AND (w.ended_at IS NOT NULL OR EXISTS(SELECT 1 FROM workout_sets s"
            " WHERE s.workout_id = w.id AND s.user_id = w.user_id AND s.done)))) AS has_ever_training",
            ctx.user_id,
            today,
        )

    by_date = {day["date"]: day for day in calendar_days}
    today_day = by_date[today]
    yesterday = by_date[today - timedelta(days=1)]
    attended = {day["date"] for day in calendar_days if day["manual"] or day["workout"]}
    sets = [
        TrainingSet(
            date=record["date"],
            name=record["name"],
            set=WorkoutSet(
                exercise_id=str(record["exercise_id"]),
                set_no=record["set_no"],
                reps=record["reps"],
                load_kg=record["load_kg"],
                done=record["done"],
                is_warmup=record["is_warmup"],
            ),
        )
        for record in set_rows
    ]
    result = summarize(
        today,
        attended,
        sets,
        {record["date"] for record in diary_rows},
        planned_today=today_day["planned"],
        missed_yesterday=yesterday["status"] == "missed",
        open_today=bool(activity_state["open_today"]),
        has_training_context=any(day["planned"] or day["manual"] or day["workout"] for day in calendar_days),
        has_ever_training=bool(activity_state["has_ever_training"]),
        days=calendar_days,
    )
    for period in result.values():
        for interval in ("current", "previous"):
            period[interval]["volume_kg"] = num(period[interval]["volume_kg"], TWO_DP)
    return result
