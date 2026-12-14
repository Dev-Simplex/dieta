"""Fábricas mínimas para os testes do motor."""

from __future__ import annotations

import itertools
from datetime import date
from decimal import Decimal

from app.motor import DictResolver, Entry, Food, Nutrients, Recipe, RecipeItem

_seq = itertools.count(1)


def d(s: str) -> date:
    return date.fromisoformat(s)


def food(name: str, kcal, carb, prot, fat, fiber=None, sodium=None, group: str | None = None, **p) -> Food:
    return Food(
        id=p.pop("id", f"f{next(_seq)}"),
        name=name,
        per100=Nutrients.per100(kcal, carb, prot, fat, fiber, sodium),
        group_id=group,
        **p,
    )


def recipe(name: str, items: list[tuple[str, str, int | float | str]], yield_g=None, **p) -> Recipe:
    """items: [("food"|"recipe", id, grams), ...]"""
    return Recipe(
        id=p.pop("id", f"r{next(_seq)}"),
        name=name,
        items=tuple(
            RecipeItem(
                grams=Decimal(str(g)),
                food_id=i if k == "food" else None,
                recipe_id=i if k == "recipe" else None,
            )
            for k, i, g in items
        ),
        yield_g=None if yield_g is None else Decimal(str(yield_g)),
    )


def entry(status: str, food_id: str, planned=None, consumed=None, slot="almoco", **p) -> Entry:
    return Entry(
        id=p.pop("id", f"e{next(_seq)}"),
        slot_id=slot,
        status=status,  # type: ignore[arg-type]
        planned_grams=None if planned is None else Decimal(str(planned)),
        consumed_grams=None if consumed is None else Decimal(str(consumed)),
        food_id=food_id,
        **p,
    )


def resolver(*foods: Food, recipes: list[Recipe] | None = None) -> DictResolver:
    return DictResolver({f.id: f for f in foods}, {r.id: r for r in (recipes or [])})


def approx(a: Decimal, b, tol="0.005") -> bool:
    return abs(a - Decimal(str(b))) <= Decimal(tol)
