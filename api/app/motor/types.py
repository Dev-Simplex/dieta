"""Tipos do motor nutricional.

Tudo em Decimal; arredondamento só na exibição (A2). Nutrientes de alimento são
por 100 g (A3). `fiber_g` e `sodium_mg` podem faltar na fonte: ficam None e o
nome entra em `missing`, para que um total nunca vire zero em silêncio.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

Macro = Literal["carb", "protein", "fat"]
Sex = Literal["male", "female"]
BmrFormula = Literal["mifflin", "harris", "katch"]
SplitMode = Literal["percent", "g_per_kg"]
EntryStatus = Literal["planned", "eaten_as_planned", "adjusted", "skipped", "extra"]

ZERO = Decimal("0")
HUNDRED = Decimal("100")

KCAL_PER_G: dict[Macro, Decimal] = {"carb": Decimal("4"), "protein": Decimal("4"), "fat": Decimal("9")}


def D(v: Decimal | int | float | str) -> Decimal:
    """Decimal a partir de qualquer número, passando por str para não herdar ruído binário."""
    return v if isinstance(v, Decimal) else Decimal(str(v))


@dataclass(frozen=True)
class Nutrients:
    kcal: Decimal = ZERO
    carb_g: Decimal = ZERO
    protein_g: Decimal = ZERO
    fat_g: Decimal = ZERO
    fiber_g: Decimal | None = None
    sodium_mg: Decimal | None = None
    missing: frozenset[str] = frozenset()  # nutrientes sem dado na fonte de algum item

    @classmethod
    def per100(
        cls,
        kcal: Decimal | int | float | str,
        carb_g: Decimal | int | float | str,
        protein_g: Decimal | int | float | str,
        fat_g: Decimal | int | float | str,
        fiber_g: Decimal | int | float | str | None = None,
        sodium_mg: Decimal | int | float | str | None = None,
    ) -> Nutrients:
        missing = set()
        if fiber_g is None:
            missing.add("fiber_g")
        if sodium_mg is None:
            missing.add("sodium_mg")
        return cls(
            kcal=D(kcal),
            carb_g=D(carb_g),
            protein_g=D(protein_g),
            fat_g=D(fat_g),
            fiber_g=None if fiber_g is None else D(fiber_g),
            sodium_mg=None if sodium_mg is None else D(sodium_mg),
            missing=frozenset(missing),
        )

    def scale(self, factor: Decimal | int | float | str) -> Nutrients:
        f = D(factor)
        return Nutrients(
            kcal=self.kcal * f,
            carb_g=self.carb_g * f,
            protein_g=self.protein_g * f,
            fat_g=self.fat_g * f,
            fiber_g=None if self.fiber_g is None else self.fiber_g * f,
            sodium_mg=None if self.sodium_mg is None else self.sodium_mg * f,
            missing=self.missing,
        )

    def __add__(self, other: Nutrients) -> Nutrients:
        return _combine(self, other, Decimal(1))

    def __sub__(self, other: Nutrients) -> Nutrients:
        return _combine(self, other, Decimal(-1))

    def macro(self, m: Macro) -> Decimal:
        return {"carb": self.carb_g, "protein": self.protein_g, "fat": self.fat_g}[m]

    @staticmethod
    def total(items: list[Nutrients]) -> Nutrients:
        acc = Nutrients()
        for n in items:
            acc = acc + n
        return acc


def _opt(a: Decimal | None, b: Decimal | None, sign: Decimal) -> Decimal | None:
    if a is None and b is None:
        return None
    return (a if a is not None else ZERO) + sign * (b if b is not None else ZERO)


def _combine(a: Nutrients, b: Nutrients, sign: Decimal) -> Nutrients:
    return Nutrients(
        kcal=a.kcal + sign * b.kcal,
        carb_g=a.carb_g + sign * b.carb_g,
        protein_g=a.protein_g + sign * b.protein_g,
        fat_g=a.fat_g + sign * b.fat_g,
        fiber_g=_opt(a.fiber_g, b.fiber_g, sign),
        sodium_mg=_opt(a.sodium_mg, b.sodium_mg, sign),
        missing=a.missing | b.missing,
    )


@dataclass(frozen=True)
class Food:
    id: str
    name: str
    per100: Nutrients
    group_id: str | None = None
    yield_factor: Decimal | None = None  # cru → cozido (frango 0,667)


@dataclass(frozen=True)
class RecipeItem:
    grams: Decimal
    food_id: str | None = None
    recipe_id: str | None = None


@dataclass(frozen=True)
class Recipe:
    id: str
    name: str
    items: tuple[RecipeItem, ...]
    yield_g: Decimal | None = None  # rendimento final; None = soma dos itens


@dataclass(frozen=True)
class Profile:
    sex: Sex
    height_cm: Decimal
    birth_date: date


@dataclass(frozen=True)
class Goal:
    """Parâmetros de um goal_period. A pessoa define; o motor calcula e mostra."""

    weight_kg: Decimal
    bmr_formula: BmrFormula = "mifflin"
    activity_factor: Decimal = Decimal("1.2")
    body_fat_pct: Decimal | None = None
    adjustment_kcal: int = 0
    adjustment_pct: Decimal = ZERO
    target_kcal_override: Decimal | None = None
    split_mode: SplitMode = "percent"
    carb_pct: Decimal | None = None
    protein_pct: Decimal | None = None
    fat_pct: Decimal | None = None
    protein_g_per_kg: Decimal | None = None
    fat_g_per_kg: Decimal | None = None
    fiber_g: Decimal | None = None
    water_ml: int | None = None


@dataclass(frozen=True)
class Targets:
    bmr: Decimal
    tdee: Decimal  # bmr × fator de atividade
    computed_kcal: Decimal  # tdee ± ajuste (o que a fórmula daria)
    kcal: Decimal  # meta final (override, se houver)
    overridden: bool
    carb_g: Decimal
    protein_g: Decimal
    fat_g: Decimal
    fiber_g: Decimal | None = None
    water_ml: int | None = None

    def as_nutrients(self) -> Nutrients:
        return Nutrients(
            kcal=self.kcal,
            carb_g=self.carb_g,
            protein_g=self.protein_g,
            fat_g=self.fat_g,
            fiber_g=self.fiber_g,
        )


@dataclass(frozen=True)
class Entry:
    """Linha do diário (planejado e consumido são a mesma tabela, A5)."""

    id: str
    slot_id: str
    status: EntryStatus
    planned_grams: Decimal | None = None
    consumed_grams: Decimal | None = None
    food_id: str | None = None
    recipe_id: str | None = None
    estimated: bool = False


@dataclass(frozen=True)
class Signal:
    nutrient: str  # kcal | carb_g | protein_g | fat_g
    state: Literal["over", "under", "ok"]
    delta: Decimal  # positivo = falta; negativo = estourou


@dataclass(frozen=True)
class DayBalance:
    target: Nutrients
    consumed: Nutrients
    pending: Nutrients  # planejado ainda não comido
    remaining: Nutrients  # meta − consumido − pendente
    remaining_if_skip: Nutrients  # meta − consumido
    has_estimates: bool
    signals: tuple[Signal, ...]


@dataclass(frozen=True)
class Substitution:
    grams: Decimal  # gramas do candidato
    delta: Nutrients  # candidato − original
    same_group: bool


@dataclass(frozen=True)
class WorkoutSet:
    exercise_id: str
    set_no: int
    reps: int | None = None
    load_kg: Decimal | None = None
    done: bool = True
    is_warmup: bool = False
