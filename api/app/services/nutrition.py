"""Ponte banco → motor: carrega alimentos/receitas em um resolver, calcula a meta vigente
e serializa números para a API (arredondamento só aqui, na saída)."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import asyncpg

from ..motor import DictResolver, Food, Goal, Nutrients, Profile, Recipe, RecipeItem, Targets, compute_targets

ONE_DP = Decimal("0.1")
TWO_DP = Decimal("0.01")


def num(x: Decimal | int | float | None, q: Decimal = ONE_DP) -> float | None:
    if x is None:
        return None
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))


def nutrients_out(n: Nutrients) -> dict[str, Any]:
    return {
        "kcal": num(n.kcal),
        "carb_g": num(n.carb_g),
        "protein_g": num(n.protein_g),
        "fat_g": num(n.fat_g),
        "fiber_g": num(n.fiber_g),
        "sodium_mg": num(n.sodium_mg),
        "missing": sorted(n.missing),
    }


def targets_out(t: Targets) -> dict[str, Any]:
    return {
        "bmr": num(t.bmr),
        "tdee": num(t.tdee),
        "computed_kcal": num(t.computed_kcal),
        "kcal": num(t.kcal),
        "overridden": t.overridden,
        "carb_g": num(t.carb_g),
        "protein_g": num(t.protein_g),
        "fat_g": num(t.fat_g),
        "fiber_g": num(t.fiber_g),
        "water_ml": t.water_ml,
    }


def targets_from_snapshot(snap: dict[str, Any]) -> Nutrients:
    return Nutrients(
        kcal=Decimal(str(snap["kcal"])),
        carb_g=Decimal(str(snap["carb_g"])),
        protein_g=Decimal(str(snap["protein_g"])),
        fat_g=Decimal(str(snap["fat_g"])),
        fiber_g=None if snap.get("fiber_g") is None else Decimal(str(snap["fiber_g"])),
    )


def food_from_row(r: asyncpg.Record) -> Food:
    return Food(
        id=str(r["id"]),
        name=r["name"],
        per100=Nutrients.per100(
            r["kcal"], r["carb_g"], r["protein_g"], r["fat_g"], r["fiber_g"], r["sodium_mg"]
        ),
        group_id=None if r["group_id"] is None else str(r["group_id"]),
        yield_factor=r["yield_factor"],
    )


async def build_resolver(conn: asyncpg.Connection, food_ids: set[str], recipe_ids: set[str]) -> DictResolver:
    """Carrega os alimentos e receitas pedidos (e as receitas dentro delas) em memória."""
    foods: dict[str, Food] = {}
    recipes: dict[str, Recipe] = {}
    pending_recipes = set(recipe_ids)
    pending_foods = set(food_ids)
    while pending_recipes:
        rows = await conn.fetch(
            "SELECT id, name, yield_g FROM recipes WHERE id = ANY($1::uuid[])", list(pending_recipes)
        )
        items = await conn.fetch(
            "SELECT recipe_id, food_id, sub_recipe_id, grams FROM recipe_items"
            " WHERE recipe_id = ANY($1::uuid[]) ORDER BY position",
            list(pending_recipes),
        )
        pending_recipes = set()
        by_recipe: dict[str, list[RecipeItem]] = {}
        for it in items:
            rid = str(it["recipe_id"])
            fid = None if it["food_id"] is None else str(it["food_id"])
            sid = None if it["sub_recipe_id"] is None else str(it["sub_recipe_id"])
            by_recipe.setdefault(rid, []).append(RecipeItem(grams=it["grams"], food_id=fid, recipe_id=sid))
            if fid:
                pending_foods.add(fid)
            if sid and sid not in recipes:
                pending_recipes.add(sid)
        for r in rows:
            rid = str(r["id"])
            recipes[rid] = Recipe(
                id=rid, name=r["name"], items=tuple(by_recipe.get(rid, ())), yield_g=r["yield_g"]
            )
        pending_recipes -= set(recipes)
    if pending_foods:
        rows = await conn.fetch(
            "SELECT id, name, kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, group_id, yield_factor"
            " FROM foods WHERE id = ANY($1::uuid[])",
            list(pending_foods),
        )
        for r in rows:
            foods[str(r["id"])] = food_from_row(r)
    return DictResolver(foods, recipes)


async def current_targets(conn: asyncpg.Connection, user_id: str, on: date) -> tuple[Targets, dict] | None:
    """Meta vigente na data (perfil + goal_period que cobre `on`). None se faltar um dos dois."""
    prof = await conn.fetchrow("SELECT sex, birth_date, height_cm FROM profiles WHERE user_id = $1", user_id)
    period = await conn.fetchrow(
        "SELECT * FROM goal_periods WHERE user_id = $1 AND daterange(starts_on, ends_on, '[]') @> $2::date",
        user_id,
        on,
    )
    if prof is None or period is None:
        return None
    goal = Goal(
        weight_kg=period["weight_kg"],
        bmr_formula=period["bmr_formula"],
        activity_factor=period["activity_factor"],
        body_fat_pct=period["body_fat_pct"],
        adjustment_kcal=period["adjustment_kcal"],
        adjustment_pct=period["adjustment_pct"],
        target_kcal_override=period["target_kcal_override"],
        split_mode=period["split_mode"],
        carb_pct=period["carb_pct"],
        protein_pct=period["protein_pct"],
        fat_pct=period["fat_pct"],
        protein_g_per_kg=period["protein_g_per_kg"],
        fat_g_per_kg=period["fat_g_per_kg"],
        fiber_g=period["fiber_g"],
        water_ml=period["water_ml"],
    )
    profile = Profile(sex=prof["sex"], height_cm=prof["height_cm"], birth_date=prof["birth_date"])
    return compute_targets(goal, profile, on), dict(period)
