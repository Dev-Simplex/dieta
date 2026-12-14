"""Nutrientes de uma entrada (plano, seção 6.2).

alimento por 100 g × gramas ÷ 100; receita resolve os itens recursivamente e
normaliza pelo rendimento. Mesma regra da planilha: o kcal vem da tabela, não
é derivado dos macros.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from .types import HUNDRED, Food, Nutrients, Recipe


class Resolver(Protocol):
    def food(self, food_id: str) -> Food: ...

    def recipe(self, recipe_id: str) -> Recipe: ...


class DictResolver:
    """Resolver em memória (testes e importador)."""

    def __init__(
        self, foods: dict[str, Food] | None = None, recipes: dict[str, Recipe] | None = None
    ) -> None:
        self.foods = foods or {}
        self.recipes = recipes or {}

    def food(self, food_id: str) -> Food:
        return self.foods[food_id]

    def recipe(self, recipe_id: str) -> Recipe:
        return self.recipes[recipe_id]


def food_nutrients(food: Food, grams: Decimal) -> Nutrients:
    return food.per100.scale(grams / HUNDRED)


def recipe_per100(recipe: Recipe, resolver: Resolver, _stack: tuple[str, ...] = ()) -> Nutrients:
    """Nutrientes por 100 g da receita pronta."""
    if recipe.id in _stack:
        raise ValueError(f"receita cíclica: {' → '.join((*_stack, recipe.id))}")
    stack = (*_stack, recipe.id)
    total = Nutrients()
    raw_grams = Decimal(0)
    for item in recipe.items:
        raw_grams += item.grams
        if item.food_id is not None:
            total = total + food_nutrients(resolver.food(item.food_id), item.grams)
        elif item.recipe_id is not None:
            sub = resolver.recipe(item.recipe_id)
            total = total + recipe_per100(sub, resolver, stack).scale(item.grams / HUNDRED)
        else:
            raise ValueError("item de receita sem alimento nem receita")
    yield_g = recipe.yield_g if recipe.yield_g is not None else raw_grams
    if yield_g <= 0:
        raise ValueError(f"receita {recipe.name} sem rendimento")
    return total.scale(HUNDRED / yield_g)


def recipe_nutrients(recipe: Recipe, grams: Decimal, resolver: Resolver) -> Nutrients:
    return recipe_per100(recipe, resolver).scale(grams / HUNDRED)


def entry_nutrients(
    grams: Decimal, resolver: Resolver, food_id: str | None = None, recipe_id: str | None = None
) -> Nutrients:
    if food_id is not None:
        return food_nutrients(resolver.food(food_id), grams)
    if recipe_id is not None:
        return recipe_nutrients(resolver.recipe(recipe_id), grams, resolver)
    raise ValueError("entrada sem alimento nem receita")
