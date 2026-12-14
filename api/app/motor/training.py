"""Treino (plano, seção 6.6): volume, 1RM estimado (Epley) e recordes.

Calorias do treino não entram na meta (A7).
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from .types import ZERO, WorkoutSet


def epley_1rm(load_kg: Decimal, reps: int) -> Decimal:
    if reps <= 0 or load_kg < 0:
        raise ValueError("reps > 0 e carga >= 0")
    if reps == 1:
        return load_kg
    # carga × (1 + reps/30), multiplicando antes de dividir para não gerar dízima
    return load_kg * (Decimal(30) + Decimal(reps)) / Decimal(30)


def set_volume(s: WorkoutSet) -> Decimal:
    if s.is_warmup or not s.done or s.reps is None or s.load_kg is None:
        return ZERO
    return Decimal(s.reps) * s.load_kg


def session_volume(sets: Iterable[WorkoutSet]) -> Decimal:
    return sum((set_volume(s) for s in sets), ZERO)


def volume_by_muscle(sets: Iterable[WorkoutSet], muscle_of: dict[str, str]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for s in sets:
        muscle = muscle_of.get(s.exercise_id, "outros")
        out[muscle] = out.get(muscle, ZERO) + set_volume(s)
    return out


def best_sets(sets: Iterable[WorkoutSet]) -> dict[str, tuple[WorkoutSet, Decimal]]:
    """Por exercício, a série com maior 1RM estimado (a candidata a recorde)."""
    best: dict[str, tuple[WorkoutSet, Decimal]] = {}
    for s in sets:
        if s.is_warmup or not s.done or not s.reps or s.load_kg is None:
            continue
        e1rm = epley_1rm(s.load_kg, s.reps)
        if s.exercise_id not in best or e1rm > best[s.exercise_id][1]:
            best[s.exercise_id] = (s, e1rm)
    return best
