"""Regras do calendário e data civil, sem banco nem servidor."""

import asyncio
from datetime import UTC, date, datetime

from app import deps
from app.deps import today_for_user
from app.motor.training_calendar import attendance_summary, calendar_days


def test_calendar_only_misses_elapsed_planned_days_and_keeps_schedule_history():
    today = date(2026, 1, 16)
    days = calendar_days(
        date(2026, 1, 5),
        date(2026, 1, 20),
        today,
        [(date(2026, 1, 5), {1, 3}), (date(2026, 1, 12), {2, 5})],
        {date(2026, 1, 14): True, date(2026, 1, 16): False},
        {date(2026, 1, 5), date(2026, 1, 13), date(2026, 1, 15)},
    )
    by_date = {day["date"]: day for day in days}

    assert by_date[date(2026, 1, 5)]["status"] == "done"
    assert by_date[date(2026, 1, 7)]["status"] == "missed"
    assert by_date[date(2026, 1, 12)]["status"] == "rest"
    assert by_date[date(2026, 1, 13)]["status"] == "done"
    assert by_date[date(2026, 1, 14)]["status"] == "missed"
    assert by_date[date(2026, 1, 15)]["status"] == "done"  # ida fora do plano
    assert by_date[date(2026, 1, 16)]["status"] == "rest"  # remarcado
    assert by_date[date(2026, 1, 20)]["status"] == "pending"


def test_summary_counts_unique_days_and_includes_attended_today():
    today = date(2026, 1, 16)  # sexta
    versions = [(date(2026, 1, 12), {1, 3, 5})]
    days = calendar_days(date(2026, 1, 12), today, today, versions, {}, {date(2026, 1, 12)})
    assert attendance_summary(days, today) == {"visits": 1, "planned_elapsed": 2, "planned_done": 1}

    days = calendar_days(date(2026, 1, 12), today, today, versions, {}, {date(2026, 1, 12), today})
    assert days[-1]["status"] == "done" and days[-1]["attended"]
    assert attendance_summary(days, today) == {"visits": 2, "planned_elapsed": 3, "planned_done": 2}

    tomorrow = date(2026, 1, 17)
    days = calendar_days(date(2026, 1, 12), tomorrow, tomorrow, versions, {}, {date(2026, 1, 12), today})
    assert days[-2]["status"] == "done"
    assert attendance_summary(days, tomorrow) == {"visits": 2, "planned_elapsed": 3, "planned_done": 2}


def test_attendance_on_rest_day_counts_as_visit_but_not_planned_day():
    today = date(2026, 1, 16)
    yesterday = date(2026, 1, 15)
    days = calendar_days(yesterday, yesterday, today, [], {}, {yesterday})
    assert days[0]["status"] == "done"
    assert attendance_summary(days, today) == {"visits": 1, "planned_elapsed": 0, "planned_done": 0}

    days = calendar_days(today, today, today, [], {}, {today})
    assert days[0]["status"] == "done" and days[0]["attended"]
    assert attendance_summary(days, today) == {"visits": 1, "planned_elapsed": 0, "planned_done": 0}


def test_planned_today_without_attendance_is_pending_not_missed():
    today = date(2026, 1, 16)
    days = calendar_days(today, today, today, [(today, {5})], {}, set())
    assert days[0]["planned"] and not days[0]["attended"]
    assert days[0]["status"] == "pending"
    assert attendance_summary(days, today) == {"visits": 0, "planned_elapsed": 0, "planned_done": 0}


def test_done_today_counts_immediately_with_or_without_a_plan():
    today = date(2026, 1, 16)
    planned = calendar_days(today, today, today, [(today, {5})], {}, {today})
    assert planned[0]["status"] == "done" and planned[0]["attended"]
    assert attendance_summary(planned, today) == {"visits": 1, "planned_elapsed": 1, "planned_done": 1}

    unplanned = calendar_days(today, today, today, [], {}, {today})
    assert not unplanned[0]["planned"] and unplanned[0]["status"] == "done"
    assert attendance_summary(unplanned, today) == {"visits": 1, "planned_elapsed": 0, "planned_done": 0}


def test_future_workout_date_does_not_mark_future_attendance():
    today = date(2026, 1, 16)
    future = date(2026, 1, 17)
    days = calendar_days(future, future, today, [(today, {6})], {}, {future})
    assert days[0]["status"] == "pending"
    assert attendance_summary(days, today)["visits"] == 0


def test_today_for_user_uses_saved_timezone_at_date_boundary(monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, zone=None):
            return datetime(2026, 1, 1, 2, 30, tzinfo=UTC).astimezone(zone)

    class Conn:
        def __init__(self, timezone):
            self.timezone = timezone

        async def fetchval(self, _query, _user_id):
            return self.timezone

    monkeypatch.setattr(deps, "datetime", FrozenDateTime)
    assert asyncio.run(today_for_user(Conn("America/Cuiaba"), "user")) == date(2025, 12, 31)
    assert asyncio.run(today_for_user(Conn("Europe/London"), "user")) == date(2026, 1, 1)
