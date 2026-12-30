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
    DAY_PAIRS,
    QUOTES,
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
        "text": "Hoje rendeu menos, e você veio mesmo assim. Guarde energia para o próximo.",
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

        async def fetchrow(self, *_args):
            return {"open_today": False, "has_ever_training": True}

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
        ("away", {TODAY - timedelta(days=7)}, [], {}),
        ("planned", set(), [], {"planned_today": True, "missed_yesterday": True}),
        ("missed_yesterday", set(), [], {"missed_yesterday": True}),
        ("rest", set(), [], {"has_training_context": True}),
        ("empty", set(), [], {}),
    ],
)
def test_day_message_priority_and_each_kind(kind, attended, sets, flags):
    result = summary(attended=attended, sets=sets, **flags)["day"]
    assert result["message"]["kind"] == kind
    assert result["current"]["training_days"] == int(TODAY in attended)
    pair_kind = "missed_yesterday" if kind == "planned" else kind
    context, quote_key = DAY_PAIRS[pair_kind][TODAY.toordinal() % len(DAY_PAIRS[pair_kind])]
    expected_text = f"Remada cavalinho superou a última vez. {context}" if kind == "improved" else context
    assert result["message"]["text"] == expected_text
    quote = result["quote"]
    assert (quote["text"], quote["author"], quote["source"]) == QUOTES[quote_key]


@pytest.mark.parametrize(
    "kind",
    ("improved", "done", "below", "missed_yesterday", "away", "rest", "planned", "in_progress", "empty"),
)
def test_quote_is_stable_within_day_and_changes_next_day(kind):
    quote = quote_for_day(TODAY, kind)
    assert quote == quote_for_day(TODAY, kind)
    assert quote != quote_for_day(TODAY + timedelta(days=1), kind)
    assert set(quote) == {"text", "author", "source"}


def test_every_quote_has_text_author_and_source():
    assert len(QUOTES) == 19
    assert {quote_key for pairs in DAY_PAIRS.values() for _, quote_key in pairs} == set(QUOTES)
    assert QUOTES["proverbs_self"] == (
        "Quem domina a si mesmo vale mais do que quem conquista uma cidade.",
        "Provérbios",
        "16:32",
    )
    assert QUOTES["proverbs_rise"] == ("O justo cai sete vezes e se levanta.", "Provérbios", "24:16")
    assert all(len(quote) == 3 and all(part.strip() for part in quote) for quote in QUOTES.values())


@pytest.mark.parametrize(
    ("kind", "args", "extra"),
    [
        ("in_progress", (True, True, False, False, True, [], False), {}),
        ("improved", (True, False, False, False, True, ["Remada"], False), {}),
        ("below", (True, False, False, False, True, [], True), {}),
        ("done", (True, False, False, False, True, [], False), {}),
        ("away", (False, False, False, False, True, [], False), {"away": True}),
        ("planned", (False, False, True, False, True, [], False), {}),
        ("missed_yesterday", (False, False, False, True, True, [], False), {}),
        ("rest", (False, False, False, False, True, [], False), {}),
        ("empty", (False, False, False, False, False, [], False), {}),
    ],
)
def test_every_day_context_stays_with_its_quote(kind, args, extra):
    seen_pairs = set()
    for offset in range(len(DAY_PAIRS[kind])):
        day = TODAY + timedelta(days=offset)
        context, quote_key = DAY_PAIRS[kind][day.toordinal() % len(DAY_PAIRS[kind])]
        message = _day_message(day, *args, **extra)
        expected = f"Remada superou a última vez. {context}" if kind == "improved" else context
        assert message["kind"] == kind
        assert message["text"] == expected
        assert quote_for_day(day, kind) == dict(
            zip(("text", "author", "source"), QUOTES[quote_key], strict=True)
        )
        assert len(message["title"]) <= 45
        assert len(message["text"]) <= 120
        seen_pairs.add((message["text"], quote_key))
    assert len(seen_pairs) == len(DAY_PAIRS[kind])


def test_improved_text_fits_with_42_character_name_and_uses_fallback_after_that():
    name = "A" * 42
    for offset in range(len(DAY_PAIRS["improved"])):
        day = TODAY + timedelta(days=offset)
        context = DAY_PAIRS["improved"][day.toordinal() % len(DAY_PAIRS["improved"])][0]
        with_name = _day_message(day, True, False, False, False, True, [name], False)
        with_fallback = _day_message(day, True, False, False, False, True, [name + "A"], False)
        assert with_name["text"] == f"{name} superou a última vez. {context}"
        assert with_fallback["text"] == f"Um exercício superou a última vez. {context}"
        assert len(with_name["text"]) <= 120
        assert len(with_fallback["text"]) <= 120


def test_planned_after_yesterday_miss_keeps_planned_title_and_uses_missed_pair():
    for offset in range(len(DAY_PAIRS["missed_yesterday"])):
        day = TODAY + timedelta(days=offset)
        result = summary(
            day,
            planned_today=True,
            missed_yesterday=True,
            has_training_context=True,
        )["day"]
        context, quote_key = DAY_PAIRS["missed_yesterday"][day.toordinal() % 3]
        assert result["message"]["kind"] == "planned"
        assert result["message"]["title"] in (
            "Hoje é uma nova chance",
            "Um novo dia para treinar",
            "Seu treino espera por você",
        )
        assert result["message"]["text"] == context
        assert result["quote"] == dict(zip(("text", "author", "source"), QUOTES[quote_key], strict=True))


def test_missed_yesterday_revised_context_keeps_its_quote():
    day = TODAY + timedelta(days=1)
    result = summary(day, missed_yesterday=True, has_training_context=True)["day"]
    assert result["message"]["text"] == "Senti sua falta no treino de ontem. Vamos retomar?"
    assert result["quote"] == {
        "text": "O justo cai sete vezes e se levanta.",
        "author": "Provérbios",
        "source": "24:16",
    }


def calendar_day(
    day: date,
    *,
    planned: bool = False,
    attended: bool = False,
    overridden: bool = False,
    status: str = "rest",
):
    return {
        "date": day,
        "planned": planned,
        "attended": attended,
        "overridden": overridden,
        "status": status,
    }


def test_away_starts_on_seventh_day_without_training():
    assert summary(attended={TODAY - timedelta(days=6)})["day"]["message"]["kind"] != "away"
    result = summary(attended={TODAY - timedelta(days=7)}, planned_today=True)["day"]
    assert result["message"]["kind"] == "away"


def test_away_needs_two_recent_misses_exceeding_completed_plans():
    missed = [
        calendar_day(TODAY - timedelta(days=offset), planned=True, status="missed") for offset in (2, 4)
    ]
    one_miss = summary(attended={TODAY - timedelta(days=6)}, days=missed[:1])["day"]
    two_misses = summary(attended={TODAY - timedelta(days=6)}, days=missed)["day"]
    fulfilled = [
        calendar_day(TODAY - timedelta(days=offset), planned=True, attended=True, status="done")
        for offset in (3, 5)
    ]
    tied = summary(attended={TODAY - timedelta(days=3), TODAY - timedelta(days=5)}, days=missed + fulfilled)[
        "day"
    ]
    assert one_miss["message"]["kind"] != "away"
    assert two_misses["message"]["kind"] == "away"
    assert tied["message"]["kind"] != "away"


@pytest.mark.parametrize(
    ("last_attended_days_ago", "expected_kind"),
    [(1, "rest"), (2, "rest"), (3, "away")],
)
def test_away_after_missed_plans_respects_a_recent_return(last_attended_days_ago, expected_kind):
    missed = [
        calendar_day(TODAY - timedelta(days=offset), planned=True, status="missed") for offset in (4, 5, 6)
    ]
    result = summary(
        attended={TODAY - timedelta(days=last_attended_days_ago)},
        has_training_context=True,
        days=missed,
    )["day"]
    assert result["message"]["kind"] == expected_kind


def test_away_counts_only_the_fourteen_days_before_today():
    miss_in_window = calendar_day(TODAY - timedelta(days=14), planned=True, status="missed")
    miss_outside = calendar_day(TODAY - timedelta(days=15), planned=True, status="missed")
    recent_miss = calendar_day(TODAY - timedelta(days=2), planned=True, status="missed")
    attended = {TODAY - timedelta(days=6)}
    assert summary(attended=attended, days=[miss_in_window, recent_miss])["day"]["message"]["kind"] == "away"
    assert summary(attended=attended, days=[miss_outside, recent_miss])["day"]["message"]["kind"] != "away"


def test_away_excludes_training_today_open_session_and_never_trained():
    old = TODAY - timedelta(days=8)
    assert summary(attended={old, TODAY})["day"]["message"]["kind"] == "done"
    assert summary(attended={old}, open_today=True)["day"]["message"]["kind"] == "in_progress"
    assert (
        summary(
            has_ever_training=False,
            days=[
                calendar_day(TODAY - timedelta(days=offset), planned=True, status="missed")
                for offset in (2, 4)
            ],
        )["day"]["message"]["kind"]
        != "away"
    )


def test_rescheduled_rest_is_not_a_missed_plan():
    days = [
        calendar_day(TODAY - timedelta(days=2), planned=False, overridden=True, status="rest"),
        calendar_day(TODAY - timedelta(days=3), planned=True, status="missed"),
    ]
    result = summary(attended={TODAY - timedelta(days=6)}, days=days)["day"]
    assert result["message"]["kind"] != "away"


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
        "away": (False, False, False, False, True, [], False, True),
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
