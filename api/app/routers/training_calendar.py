"""Plano semanal, presença manual e frequência do treino."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from ..db import user_conn
from ..deps import Ctx, get_user_ctx, today_for_user
from ..motor.training_calendar import attendance_summary, calendar_days

router = APIRouter(prefix="/training/calendar", tags=["treino"])


class ScheduleIn(BaseModel):
    weekdays: list[int] = Field(max_length=7)

    @field_validator("weekdays")
    @classmethod
    def valid_weekdays(cls, weekdays: list[int]) -> list[int]:
        if any(day < 1 or day > 7 for day in weekdays) or len(set(weekdays)) != len(weekdays):
            raise ValueError("Use cada dia da semana uma vez, de 1 (segunda) a 7 (domingo)")
        return sorted(weekdays)


class PlannedIn(BaseModel):
    planned: bool


class AttendanceIn(BaseModel):
    attended: bool


async def _days(conn, user_id: str, start: date, end: date, today: date) -> list[dict[str, Any]]:
    versions = await conn.fetch(
        "SELECT starts_on, weekdays FROM training_schedule_versions"
        " WHERE user_id = $1 AND starts_on <= $2 ORDER BY starts_on",
        user_id,
        end,
    )
    overrides = await conn.fetch(
        "SELECT date, planned FROM training_day_overrides WHERE user_id = $1 AND date BETWEEN $2 AND $3",
        user_id,
        start,
        end,
    )
    manual = await conn.fetch(
        "SELECT date FROM training_attendance WHERE user_id = $1 AND date BETWEEN $2 AND $3",
        user_id,
        start,
        end,
    )
    activity = await conn.fetch(
        "SELECT DISTINCT w.date FROM workouts w WHERE w.user_id = $1"
        " AND w.date BETWEEN $2 AND $3"
        " AND (w.ended_at IS NOT NULL"
        " OR EXISTS (SELECT 1 FROM workout_sets s WHERE s.workout_id = w.id"
        " AND s.user_id = w.user_id AND s.done))",
        user_id,
        start,
        end,
    )
    manual_dates = {visit["date"] for visit in manual if visit["date"] <= today}
    workout_dates = {visit["date"] for visit in activity if visit["date"] <= today}
    days = calendar_days(
        start,
        end,
        today,
        [(version["starts_on"], set(version["weekdays"])) for version in versions],
        {override["date"]: override["planned"] for override in overrides},
        manual_dates | workout_dates,
    )
    return [
        {**day, "manual": day["date"] in manual_dates, "workout": day["date"] in workout_dates}
        for day in days
    ]


@router.get("")
async def month_calendar(
    year: int | None = Query(default=None, ge=2000, le=9998),
    month: int | None = Query(default=None, ge=1, le=12),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        selected_year = year or today.year
        selected_month = month or today.month
        start = date(selected_year, selected_month, 1)
        end = date(selected_year, selected_month, calendar.monthrange(selected_year, selected_month)[1])
        return {
            "year": selected_year,
            "month": selected_month,
            "today": today,
            "days": await _days(conn, ctx.user_id, start, end, today),
        }


@router.get("/summary")
async def frequency_summary(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        starts = {
            "week": today - timedelta(days=today.weekday()),
            "month": today.replace(day=1),
            "year": today.replace(month=1, day=1),
        }
        all_days = await _days(conn, ctx.user_id, min(starts.values()), today, today)
        return {
            period: attendance_summary([day for day in all_days if day["date"] >= start], today)
            for period, start in starts.items()
        }


@router.get("/schedule")
async def get_schedule(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        latest = await conn.fetchrow(
            "SELECT starts_on, weekdays FROM training_schedule_versions"
            " WHERE user_id = $1 ORDER BY starts_on DESC LIMIT 1",
            ctx.user_id,
        )
        return {
            "weekdays": list(latest["weekdays"]) if latest else [],
            "effective_from": latest["starts_on"] if latest else None,
        }


@router.put("/schedule")
async def put_schedule(body: ScheduleIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        exists = await conn.fetchval(
            "SELECT 1 FROM training_schedule_versions WHERE user_id = $1 LIMIT 1", ctx.user_id
        )
        effective_from = today + timedelta(days=1) if exists else today
        await conn.execute(
            "INSERT INTO training_schedule_versions (user_id, starts_on, weekdays) VALUES ($1, $2, $3)"
            " ON CONFLICT (user_id, starts_on) DO UPDATE SET weekdays = EXCLUDED.weekdays",
            ctx.user_id,
            effective_from,
            body.weekdays,
        )
        return {"weekdays": body.weekdays, "effective_from": effective_from}


@router.put("/{day}/attendance")
async def put_attendance(day: date, body: AttendanceIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        if day > today:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Presença futura não pode ser marcada")
        if body.attended:
            await conn.execute(
                "INSERT INTO training_attendance (user_id, date) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                ctx.user_id,
                day,
            )
        else:
            await conn.execute(
                "DELETE FROM training_attendance WHERE user_id = $1 AND date = $2", ctx.user_id, day
            )
        manual = await conn.fetchval(
            "SELECT 1 FROM training_attendance WHERE user_id = $1 AND date = $2", ctx.user_id, day
        )
        completed = await conn.fetchval(
            "SELECT 1 FROM workouts WHERE user_id = $1 AND date = $2 AND ended_at IS NOT NULL LIMIT 1",
            ctx.user_id,
            day,
        )
        return {"manual": bool(manual), "attended": bool(manual or completed)}


@router.put("/{day}/planned")
async def put_planned(day: date, body: PlannedIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        if day < today:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "O plano de dias passados não muda")
        await conn.execute(
            "INSERT INTO training_day_overrides (user_id, date, planned) VALUES ($1, $2, $3)"
            " ON CONFLICT (user_id, date) DO UPDATE SET planned = EXCLUDED.planned",
            ctx.user_id,
            day,
            body.planned,
        )
        return {"date": day, "planned": body.planned}


@router.delete("/{day}/planned")
async def reset_planned(day: date, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        today = await today_for_user(conn, ctx.user_id)
        if day < today:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "O plano de dias passados não muda")
        await conn.execute(
            "DELETE FROM training_day_overrides WHERE user_id = $1 AND date = $2", ctx.user_id, day
        )
        return {"date": day, "reset": True}
