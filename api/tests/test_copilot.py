"""Pure Copiloto rules: dates, numbers, and truthful, stable copy."""

from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from app.deps import get_user_ctx
from app.motor.copilot import (
    QUOTES_BY_THEME,
    TrainingSet,
    _day_message,
    _period_message,
    _volume_text,
    period_bounds,
    quote_for_day,
    summarize,
)
from app.motor.types import WorkoutSet
from app.routers import copilot as copilot_router

TODAY = date(2026, 12, 29)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1120", "1.120"),
        ("1120.5", "1.120,5"),
        ("999", "999"),
    ],
)
def test_volume_text_uses_brazilian_grouping(value, expected):
    assert _volume_text(Decimal(value)) == expected


def test_requested_improved_and_below_copy():
    days = sorted(
        (TODAY + timedelta(days=offset) for offset in range(3)),
        key=lambda day: day.toordinal() % 3,
    )
    improved = [
        _day_message(day, True, False, False, False, True, ["Remada cavalinho"], False) for day in days
    ]
    assert [message["title"] for message in improved] == [
        "Hoje você superou o você de antes",
        "Parabéns, você se superou hoje",
        "Você foi além da última vez",
    ]
    below = _day_message(days[1], True, False, False, False, True, [], True)
    assert below == {
        "kind": "below",
        "title": "Nem todo dia é de recorde",
        "text": "Hoje ficou abaixo da última vez. Descanse e volte amanhã com calma.",
    }


def entry(
    day: date,
    exercise: str = "remada",
    name: str = "Remada cavalinho",
    load: str = "50",
    *,
    reps: int = 8,
    warmup: bool = False,
    done: bool = True,
) -> TrainingSet:
    return TrainingSet(day, name, WorkoutSet(exercise, 1, reps, Decimal(load), done, warmup))


def summary(
    day: date = TODAY, attended: set[date] | None = None, sets: list[TrainingSet] | None = None, **flags
):
    return summarize(day, attended or set(), sets or [], set(), **flags)


async def test_serialized_summary_volumes_are_json_numbers_without_database(monkeypatch):
    yesterday = TODAY - timedelta(days=1)

    class FakeConn:
        async def fetch(self, query, *_args):
            if "FROM workout_sets" not in query:
                return []
            return [
                {
                    "date": day,
                    "exercise_id": "remada",
                    "name": "Remada cavalinho",
                    "set_no": 1,
                    "reps": 8,
                    "load_kg": Decimal(load),
                    "done": True,
                    "is_warmup": False,
                }
                for day, load in [(yesterday, "120"), (TODAY, "140")]
            ]

        async def fetchval(self, *_args):
            return False

    @asynccontextmanager
    async def fake_user_conn(*_args):
        yield FakeConn()

    async def fake_today(*_args):
        return TODAY

    async def fake_days(*_args):
        return [
            {"date": day, "planned": False, "status": "done", "manual": False, "workout": True}
            for day in (yesterday, TODAY)
        ]

    monkeypatch.setattr(copilot_router, "user_conn", fake_user_conn)
    monkeypatch.setattr(copilot_router, "today_for_user", fake_today)
    monkeypatch.setattr(copilot_router, "_days", fake_days)
    app = FastAPI()
    app.include_router(copilot_router.router)
    app.dependency_overrides[get_user_ctx] = lambda: SimpleNamespace(user_id="person", actor="screen")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/copilot/summary")
    assert response.status_code == 200
    payload = response.json()
    assert payload["day"]["current"]["volume_kg"] == 1120.0
    assert payload["day"]["previous"]["volume_kg"] == 960.0
    for period in ("day", "week", "month", "year"):
        for interval in ("current", "previous"):
            assert isinstance(payload[period][interval]["volume_kg"], (int, float))


def test_period_boundaries_keep_same_elapsed_slice():
    march = period_bounds(date(2026, 3, 31))
    assert march["week"].start == date(2026, 3, 30)
    assert march["week"].previous_start == date(2026, 3, 23)
    assert march["week"].previous_end == date(2026, 3, 24)
    assert march["month"].previous_start == date(2026, 2, 1)
    assert march["month"].previous_end == date(2026, 2, 28)
    assert period_bounds(date(2024, 2, 29))["year"].previous_end == date(2023, 2, 28)
    january = period_bounds(date(2026, 1, 2))
    assert january["year"].previous_start == date(2025, 1, 1)
    assert january["year"].previous_end == date(2025, 1, 2)
    assert january["month"].previous_start == date(2025, 12, 1)
    assert january["month"].previous_end == date(2025, 12, 2)
    assert january["day"].previous_start == date(2026, 1, 1)


@pytest.mark.parametrize(
    ("kind", "attended", "sets", "flags"),
    [
        (
            "in_progress",
            {TODAY},
            [entry(TODAY - timedelta(days=1)), entry(TODAY, load="60")],
            {"open_today": True},
        ),
        ("improved", {TODAY}, [entry(TODAY - timedelta(days=1)), entry(TODAY, load="60")], {}),
        ("below", {TODAY}, [entry(TODAY - timedelta(days=1)), entry(TODAY, load="40")], {}),
        ("done", {TODAY}, [entry(TODAY)], {}),
        ("planned", set(), [], {"planned_today": True, "missed_yesterday": True}),
        ("missed_yesterday", set(), [], {"missed_yesterday": True}),
        ("rest", set(), [], {"has_training_context": True}),
        ("empty", set(), [], {}),
    ],
)
def test_day_message_priority_and_each_kind(kind, attended, sets, flags):
    result = summary(attended=attended, sets=sets, **flags)["day"]
    assert result["message"]["kind"] == kind
    assert result["current"]["training_days"] == len(attended)
    theme = {
        "improved": "achievement",
        "done": "achievement",
        "below": "patience",
        "missed_yesterday": "patience",
        "rest": "patience",
        "planned": "beginning",
        "in_progress": "beginning",
        "empty": "beginning",
    }[kind]
    quote = result["quote"]
    assert (quote["text"], quote["author"], quote["source"]) in QUOTES_BY_THEME[theme]


@pytest.mark.parametrize(
    "kind",
    ("improved", "done", "below", "missed_yesterday", "rest", "planned", "in_progress", "empty"),
)
def test_quote_is_stable_within_day_and_changes_next_day(kind):
    quote = quote_for_day(TODAY, kind)
    assert quote == quote_for_day(TODAY, kind)
    assert quote != quote_for_day(TODAY + timedelta(days=1), kind)
    assert set(quote) == {"text", "author", "source"}


def test_every_quote_has_text_author_and_source():
    assert {theme: len(quotes) for theme, quotes in QUOTES_BY_THEME.items()} == {
        "achievement": 6,
        "patience": 6,
        "beginning": 5,
    }
    for quotes in QUOTES_BY_THEME.values():
        assert all(len(quote) == 3 and all(part.strip() for part in quote) for quote in quotes)


def test_today_counts_completed_session_manual_presence_and_sets_without_warmup():
    yesterday = TODAY - timedelta(days=1)
    result = summarize(
        TODAY,
        {yesterday, TODAY},
        [entry(yesterday), entry(TODAY), entry(TODAY, warmup=True), entry(TODAY, done=False)],
        {yesterday, TODAY},
    )
    assert result["day"]["current"] == {
        "training_days": 1,
        "sets_done": 1,
        "volume_kg": Decimal("400"),
        "diary_days": 1,
    }
    assert result["day"]["previous"]["training_days"] == 1
    assert result["day"]["improved_exercises"] == []


def test_last_prior_date_and_improvement_by_load_or_volume():
    two_days = TODAY - timedelta(days=2)
    yesterday = TODAY - timedelta(days=1)
    result = summary(
        attended={TODAY},
        sets=[
            entry(two_days, load="100"),
            entry(yesterday, load="50"),
            entry(TODAY, load="55"),
            entry(yesterday, "supino", "Supino", load="50", reps=8),
            entry(TODAY, "supino", "Supino", load="40", reps=12),
            entry(TODAY, "novo", "Novo exercício", load="100"),
        ],
    )["day"]
    assert result["message"]["kind"] == "improved"
    assert result["improved_exercises"] == ["Remada cavalinho", "Supino"]


def test_below_requires_both_measures_lower_and_no_exercise_improved():
    yesterday = TODAY - timedelta(days=1)
    result = summary(
        attended={TODAY},
        sets=[entry(yesterday), entry(TODAY, load="40", reps=7)],
    )["day"]
    assert result["message"]["kind"] == "below"
    assert result["improved_exercises"] == []
    equal_load = summary(
        attended={TODAY},
        sets=[entry(yesterday), entry(TODAY, load="50", reps=7)],
    )["day"]
    assert equal_load["message"]["kind"] == "done"


def test_zero_repetition_does_not_create_an_improvement():
    yesterday = TODAY - timedelta(days=1)
    result = summary(
        attended={TODAY},
        sets=[entry(yesterday), entry(TODAY, load="60", reps=0)],
    )["day"]
    assert result["message"]["kind"] == "done"
    assert result["improved_exercises"] == []


@pytest.mark.parametrize(
    ("kind", "current", "previous"),
    [
        ("empty", set(), set()),
        ("first", {TODAY}, set()),
        ("ahead", {TODAY, TODAY - timedelta(days=1)}, {TODAY - timedelta(days=7)}),
        ("same", {TODAY}, {TODAY - timedelta(days=7)}),
        ("behind", set(), {TODAY - timedelta(days=7)}),
    ],
)
def test_week_period_kinds(kind, current, previous):
    result = summary(attended=current | previous)["week"]
    assert result["message"]["kind"] == kind


def test_period_volume_breaks_tie_and_behind_says_what_is_missing():
    last_week = TODAY - timedelta(days=7)
    ahead = summary(
        attended={TODAY, last_week},
        sets=[entry(last_week, load="40"), entry(TODAY, load="50")],
    )["week"]
    assert ahead["message"]["kind"] == "ahead"
    assert "80 kg a mais" in ahead["message"]["text"]
    behind = summary(
        attended={TODAY, last_week},
        sets=[entry(last_week, load="50"), entry(TODAY, load="40")],
    )["week"]
    assert behind["message"]["kind"] == "behind"
    assert "80 kg" in behind["message"]["text"]


def test_singular_plural_stability_and_copy_limits():
    for offset in range(3):
        day = TODAY + timedelta(days=offset)
        previous = day - timedelta(days=7)
        one = summary(day, {day, previous})["week"]
        assert one == summary(day, {day, previous})["week"]
        assert "1 treino" in one["message"]["text"]
        two = summary(day, {previous, previous - timedelta(days=1)})["week"]
        assert "2 treinos" in two["message"]["text"]
        for flags in (
            {},
            {"planned_today": True},
            {"missed_yesterday": True},
            {"has_training_context": True},
            {"open_today": True},
        ):
            result = summary(day, **flags)
            for period in result.values():
                assert len(period["message"]["title"]) <= 45
                assert len(period["message"]["text"]) <= 120


def test_each_kind_has_three_stable_variations_within_limits():
    day_cases = {
        "in_progress": (True, True, False, False, True, [], False),
        "improved": (True, False, False, False, True, ["Remada"], False),
        "below": (True, False, False, False, True, [], True),
        "done": (True, False, False, False, True, [], False),
        "planned": (False, False, True, False, True, [], False),
        "missed_yesterday": (False, False, False, True, True, [], False),
        "rest": (False, False, False, False, True, [], False),
        "empty": (False, False, False, False, False, [], False),
    }
    for kind, args in day_cases.items():
        messages = [_day_message(TODAY + timedelta(days=i), *args) for i in range(3)]
        assert {message["kind"] for message in messages} == {kind}
        assert len({(message["title"], message["text"]) for message in messages}) == 3
        assert all(len(message["title"]) <= 45 and len(message["text"]) <= 120 for message in messages)

    def metrics(days: int, volume: int):
        return {"training_days": days, "volume_kg": Decimal(volume)}

    period_cases = {
        "empty": (metrics(0, 0), metrics(0, 0)),
        "first": (metrics(1, 100), metrics(0, 0)),
        "ahead": (metrics(2, 100), metrics(1, 200)),
        "same": (metrics(1, 100), metrics(1, 100)),
        "behind": (metrics(1, 100), metrics(2, 200)),
    }
    for kind, (current, previous) in period_cases.items():
        messages = [_period_message("week", TODAY + timedelta(days=i), current, previous) for i in range(3)]
        assert {message["kind"] for message in messages} == {kind}
        assert len({(message["title"], message["text"]) for message in messages}) == 3
        assert all(len(message["title"]) <= 45 and len(message["text"]) <= 120 for message in messages)
