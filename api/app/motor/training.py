"""Treino (plano, seção 6.6): volume, 1RM estimado (Epley), recordes e progressão (linear, dupla e tripla).

Calorias do treino não entram na meta (A7).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from .types import ZERO, WorkoutSet

ProgressionKind = Literal["none", "linear", "double", "triple"]
ProgressionAction = Literal["repeat", "add_load", "add_reps", "add_set"]


@dataclass(frozen=True)
class ProgressionRule:
    kind: ProgressionKind = "none"
    target_sets: int = 3
    target_reps: int = 10
    rep_min: int | None = None
    rep_max: int | None = None
    set_min: int | None = None
    set_max: int | None = None
    load_step_kg: Decimal = Decimal("2.5")


@dataclass(frozen=True)
class ProgressionSuggestion:
    kind: ProgressionKind
    action: ProgressionAction
    sets: int
    reps: int
    load_kg: Decimal | None
    reason: str


def _fmt_kg(val: Decimal) -> str:
    s = f"{val.normalize():f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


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


def suggest_progression(
    rule: ProgressionRule,
    previous_sets: Sequence[WorkoutSet],
) -> ProgressionSuggestion:
    """Calcula a meta da próxima sessão pela regra de progressão e pela última sessão feita.

    - none: repete a carga da última vez com target_sets × target_reps.
    - linear: se todas as séries de trabalho bateram target_reps (e pelo menos target_sets
      séries feitas), sobe carga em load_step_kg mantendo séries e repetições.
    - double: trabalha na faixa [rep_min, rep_max]. Enquanto alguma série ficar abaixo de
      rep_max, mantém a carga e busca +1 repetição; quando todas baterem rep_max, sobe a
      carga em load_step_kg e volta para rep_min.
    - triple: trabalha em [set_min, set_max] e [rep_min, rep_max]. Primeiro sobe reps até
      rep_max em todas as séries; depois acrescenta +1 série (voltando a rep_min) até set_max;
      quando bater set_max × rep_max, sobe carga em load_step_kg e volta a set_min × rep_min.
    """
    working = [s for s in previous_sets if s.done and not s.is_warmup]
    base_sets = max(1, rule.set_min if rule.kind == "triple" and rule.set_min else rule.target_sets)
    base_reps = max(
        1, rule.rep_min if rule.kind in ("double", "triple") and rule.rep_min else rule.target_reps
    )

    if not working:
        return ProgressionSuggestion(
            kind=rule.kind,
            action="repeat",
            sets=base_sets,
            reps=base_reps,
            load_kg=None,
            reason="Primeira sessão: defina a carga inicial confortável",
        )

    loads = [s.load_kg for s in working if s.load_kg is not None]
    last_load = max(loads) if loads else None
    reps_done = [s.reps for s in working if s.reps is not None]
    min_reps = min(reps_done) if reps_done else 0
    done_count = len(working)
    step = rule.load_step_kg if rule.load_step_kg > ZERO else Decimal("2.5")

    if rule.kind == "none":
        if last_load is None:
            return ProgressionSuggestion(
                "none", "repeat", base_sets, base_reps, None, "Repetir a referência da rotina"
            )
        return ProgressionSuggestion(
            "none",
            "repeat",
            rule.target_sets,
            rule.target_reps,
            last_load,
            f"Última carga: {_fmt_kg(last_load)} kg",
        )

    if rule.kind == "linear":
        target_sets = max(1, rule.target_sets)
        target_reps = max(1, rule.target_reps)
        if last_load is not None and done_count >= target_sets and min_reps >= target_reps:
            next_load = last_load + step
            return ProgressionSuggestion(
                "linear",
                "add_load",
                target_sets,
                target_reps,
                next_load,
                (
                    f"Subir para {_fmt_kg(next_load)} kg"
                    f" (bateu {target_sets}×{target_reps} com {_fmt_kg(last_load)} kg)"
                ),
            )
        return ProgressionSuggestion(
            "linear",
            "repeat",
            target_sets,
            target_reps,
            last_load,
            f"Manter {_fmt_kg(last_load)} kg até fechar {target_sets}×{target_reps}"
            if last_load is not None
            else f"Buscar {target_sets}×{target_reps}",
        )

    if rule.kind == "double":
        target_sets = max(1, rule.target_sets)
        r_min = max(1, rule.rep_min or rule.target_reps or 8)
        r_max = max(r_min, rule.rep_max or (r_min + 4))
        if done_count >= target_sets and min_reps >= r_max and last_load is not None:
            next_load = last_load + step
            return ProgressionSuggestion(
                "double",
                "add_load",
                target_sets,
                r_min,
                next_load,
                (
                    f"Subir para {_fmt_kg(next_load)} kg e voltar para {r_min} reps"
                    f" (fechou {target_sets}×{r_max})"
                ),
            )
        next_reps = min(r_max, max(r_min, min_reps + 1))
        if next_reps > min_reps and min_reps >= r_min:
            return ProgressionSuggestion(
                "double",
                "add_reps",
                target_sets,
                next_reps,
                last_load,
                f"Manter {_fmt_kg(last_load)} kg e buscar {next_reps} reps (faixa {r_min}–{r_max})"
                if last_load is not None
                else f"Buscar {next_reps} reps (faixa {r_min}–{r_max})",
            )
        return ProgressionSuggestion(
            "double",
            "repeat",
            target_sets,
            r_min,
            last_load,
            f"Manter {_fmt_kg(last_load)} kg até firmar {target_sets}×{r_min}"
            if last_load is not None
            else f"Buscar {target_sets}×{r_min}",
        )

    # triple progression: reps -> sets -> load
    s_min = max(1, rule.set_min or rule.target_sets or 3)
    s_max = max(s_min, rule.set_max or (s_min + 2))
    r_min = max(1, rule.rep_min or rule.target_reps or 8)
    r_max = max(r_min, rule.rep_max or (r_min + 4))
    cur_sets = max(s_min, min(s_max, done_count))

    if done_count >= s_max and min_reps >= r_max and last_load is not None:
        next_load = last_load + step
        return ProgressionSuggestion(
            "triple",
            "add_load",
            s_min,
            r_min,
            next_load,
            f"Subir para {_fmt_kg(next_load)} kg e recomeçar em {s_min}×{r_min} (fechou {s_max}×{r_max})",
        )
    if done_count >= cur_sets and min_reps >= r_max and cur_sets < s_max:
        next_sets = cur_sets + 1
        return ProgressionSuggestion(
            "triple",
            "add_set",
            next_sets,
            r_min,
            last_load,
            f"Subir para {next_sets} séries de {r_min} reps"
            + (f" com {_fmt_kg(last_load)} kg" if last_load is not None else ""),
        )
    next_reps = min(r_max, max(r_min, min_reps + 1))
    if next_reps > min_reps and min_reps >= r_min:
        return ProgressionSuggestion(
            "triple",
            "add_reps",
            cur_sets,
            next_reps,
            last_load,
            f"Manter {cur_sets} séries"
            + (f" com {_fmt_kg(last_load)} kg" if last_load is not None else "")
            + f" e buscar {next_reps} reps",
        )
    return ProgressionSuggestion(
        "triple",
        "repeat",
        cur_sets,
        r_min,
        last_load,
        f"Firmar {cur_sets}×{r_min}" + (f" com {_fmt_kg(last_load)} kg" if last_load is not None else ""),
    )
