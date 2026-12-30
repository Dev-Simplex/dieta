"""Estados e contagens do calendário de treino, sem acesso a banco ou relógio."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Literal, TypedDict


class CalendarDay(TypedDict):
    date: date
    planned: bool
    attended: bool
    overridden: bool
    status: Literal["done", "missed", "pending", "rest"]


def calendar_days(
    start: date,
    end: date,
    today: date,
    versions: Sequence[tuple[date, set[int]]],
    overrides: Mapping[date, bool],
    attended: set[date],
) -> list[CalendarDay]:
    """Versões preservam o plano passado; segunda-feira é o dia 1."""
    ordered = sorted(versions, key=lambda version: version[0])
    current_weekdays: set[int] = set()
    version_index = 0
    result: list[CalendarDay] = []
    day = start
    while day <= end:
        while version_index < len(ordered) and ordered[version_index][0] <= day:
            current_weekdays = ordered[version_index][1]
            version_index += 1
        planned = overrides.get(day, day.isoweekday() in current_weekdays)
        # Presença já conta hoje; falta só aparece depois da virada da data civil.
        done = day <= today and day in attended
        status: Literal["done", "missed", "pending", "rest"]
        if done:
            status = "done"
        elif planned and day < today:
            status = "missed"
        elif planned:
            status = "pending"
        else:
            status = "rest"
        result.append(
            {
                "date": day,
                "planned": planned,
                "attended": done,
                "overridden": day in overrides,
                "status": status,
            }
        )
        day += timedelta(days=1)
    return result


def attendance_summary(days: Sequence[CalendarDay], today: date) -> dict[str, int]:
    """Hoje feito conta na hora; hoje planejado sem treino ainda não entra na aderência."""
    return {
        "visits": sum(day["attended"] for day in days if day["date"] <= today),
        "planned_elapsed": sum(
            day["planned"] and (day["date"] < today or day["attended"])
            for day in days
            if day["date"] <= today
        ),
        "planned_done": sum(day["planned"] and day["attended"] for day in days if day["date"] <= today),
    }
