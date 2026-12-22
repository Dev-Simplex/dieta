"""Treino (plano, seção 6.6): volume, 1RM (Epley e Brzycki), recordes e progressão (linear, dupla e tripla).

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


# Acima disto não há 1RM estimado (Epley e Brzycki): 100 kg × 36 daria 3.600 kg e 50 kg × 27
# bateria o recorde de um 80 kg × 5 (issue #12).
TETO_REPS_1RM = 12


def epley_1rm(load_kg: Decimal, reps: int) -> Decimal | None:
    """1RM pelo Epley: carga × (1 + reps/30). Com mais de `TETO_REPS_1RM` repetições, `None`."""
    if reps <= 0 or load_kg < 0:
        raise ValueError("reps > 0 e carga >= 0")
    if reps > TETO_REPS_1RM:
        return None
    if reps == 1:
        return load_kg
    # carga × (1 + reps/30), multiplicando antes de dividir para não gerar dízima
    return load_kg * (Decimal(30) + Decimal(reps)) / Decimal(30)


def brzycki_1rm(load_kg: Decimal, reps: int) -> Decimal | None:
    """1RM pelo Brzycki: carga × 36 ÷ (37 − reps). Com mais de `TETO_REPS_1RM` repetições, `None`."""
    if reps <= 0 or load_kg < 0:
        raise ValueError("reps > 0 e carga >= 0")
    if reps > TETO_REPS_1RM:
        return None
    return load_kg * Decimal(36) / Decimal(37 - reps)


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


# ---------------------------------------------------------------- mapa muscular (issue #4)

# Músculo do catálogo (em português, como a semente grava) → regiões do boneco. A região é o `slug`
# do MuscleMap. Tupla vazia é decisão explícita: o músculo não tem região no boneco. Todo valor de
# `MUSCULO` da semente precisa estar aqui (o teste confere); termo novo na semente pede uma linha nova.
REGIAO_POR_MUSCULO: dict[str, tuple[str, ...]] = {
    # tronco
    "abdômen": ("abs",),
    "abdômen inferior": ("abs",),
    "oblíquos": ("obliques",),
    "core": ("abs", "obliques"),
    "peitoral": ("chest",),
    "peitoral superior": ("chest",),
    "serrátil anterior": ("serratus",),
    "dorsal": ("upper-back",),
    "parte superior das costas": ("upper-back",),
    "costas": ("upper-back",),
    "romboides": ("rhomboids",),
    "lombar": ("lower-back",),
    # braços e ombros
    "bíceps": ("biceps",),
    "braquial": ("biceps",),
    "tríceps": ("triceps",),
    "antebraços": ("forearm",),
    "flexores do punho": ("forearm",),
    "extensores do punho": ("forearm",),
    "punhos": ("forearm",),
    "mãos": ("forearm",),
    "pegada": ("forearm",),
    "deltoides": ("deltoids",),
    "ombros": ("deltoids",),
    "deltoide posterior": ("deltoids",),
    "manguito rotador": ("rotator-cuff",),
    "trapézio": ("trapezius",),
    "levantador da escápula": ("neck",),
    "esternocleidomastoideo": ("neck",),
    # pernas
    "glúteos": ("gluteal",),
    "abdutores": ("gluteal",),
    "quadríceps": ("quadriceps",),
    "flexores do quadril": ("quadriceps",),
    "adutores": ("adductors",),
    "virilha": ("adductors",),
    "parte interna da coxa": ("adductors",),
    "posteriores da coxa": ("hamstring",),
    "panturrilhas": ("calves",),
    "sóleo": ("calves",),
    "canelas": ("tibialis",),
    # sem região no boneco
    "tornozelos": (),
    "estabilizadores do tornozelo": (),
    "pés": (),
    "sistema cardiovascular": (),
}

# Reserva para o exercício sem `primary_muscle` (os da própria pessoa): o grupo largo. Grupo ambíguo
# ou sem corpo para pintar fica sem região, e a série vai para "fora do boneco".
REGIAO_POR_GRUPO: dict[str, tuple[str, ...]] = {
    "peito": ("chest",),
    "bíceps": ("biceps",),
    "tríceps": ("triceps",),
    "antebraço": ("forearm",),
    "ombros": ("deltoids",),
    "abdômen": ("abs",),
    "costas": ("upper-back",),
    "pescoço": ("neck",),
    "pernas": (),
    "cardio": (),
    "mobilidade": (),
}

PESO_PRINCIPAL = Decimal(1)
PESO_SECUNDARIO = Decimal("0.4")


@dataclass(frozen=True)
class ExerciseMuscles:
    """Os músculos de um exercício, como o catálogo guarda."""

    primary: str | None = None
    secondary: tuple[str, ...] = ()
    group: str | None = None


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


def _regions_of(m: ExerciseMuscles) -> tuple[dict[str, Decimal], bool]:
    """Peso de cada região numa série do exercício, e se o músculo principal ficou sem região.

    Cada região recebe só o maior peso da série, nunca a soma: dorsal (principal) com costas
    (secundário) é 1 em `upper-back`, não 1,4.
    """
    weights: dict[str, Decimal] = {}
    primary = _norm(m.primary)
    regions = REGIAO_POR_MUSCULO.get(primary, ()) if primary else REGIAO_POR_GRUPO.get(_norm(m.group), ())
    for region in regions:
        weights[region] = PESO_PRINCIPAL
    for muscle in m.secondary:
        for region in REGIAO_POR_MUSCULO.get(_norm(muscle), ()):
            if region not in weights:
                weights[region] = PESO_SECUNDARIO
    return weights, not regions


def muscle_map_sets(
    sets: Iterable[WorkoutSet], muscles_of: dict[str, ExerciseMuscles]
) -> tuple[dict[str, Decimal], int]:
    """Séries por região do boneco: `(região → séries, séries fora do boneco)`.

    Conta toda série feita e sem aquecimento, com ou sem carga. O principal vale 1 e cada secundário
    0,4. A série cujo músculo principal não tem região (cardio, tornozelo, grupo ambíguo) entra em
    "fora do boneco"; os secundários dela ainda pintam, porque a série os treinou.
    """
    out: dict[str, Decimal] = {}
    unmapped = 0
    for s in sets:
        if s.is_warmup or not s.done:
            continue
        weights, no_region = _regions_of(muscles_of.get(s.exercise_id, ExerciseMuscles()))
        if no_region:
            unmapped += 1
        for region, w in weights.items():
            out[region] = out.get(region, ZERO) + w
    return out, unmapped


def _is_work_set(s: WorkoutSet) -> bool:
    """Série que conta: feita, sem aquecimento, com reps e carga informadas."""
    return not s.is_warmup and s.done and bool(s.reps) and s.load_kg is not None


RecordKind = Literal["load", "one_rm", "volume"]
RECORD_KINDS: tuple[RecordKind, ...] = ("load", "one_rm", "volume")


def _record_marks(s: WorkoutSet) -> dict[RecordKind, Decimal]:
    """Marcas da série por tipo. Acima do teto de reps não há marca de 1RM (a chave não existe)."""
    assert s.reps is not None and s.load_kg is not None
    marks: dict[RecordKind, Decimal] = {
        "load": s.load_kg,
        "volume": Decimal(s.reps) * s.load_kg,
    }
    one_rm = epley_1rm(s.load_kg, s.reps)
    if one_rm is not None:
        marks["one_rm"] = one_rm
    return marks


def _is_record_candidate(s: WorkoutSet) -> bool:
    return _is_work_set(s) and s.load_kg is not None and s.load_kg > ZERO


def session_records(
    previous: Iterable[WorkoutSet], current: Sequence[WorkoutSet]
) -> list[tuple[RecordKind, ...]]:
    """Quais recordes (carga, 1RM Epley, volume da série) cada série da sessão bate.

    `previous` são as séries das sessões anteriores (o chamador já cortou por `(date, created_at)`);
    `current` são as séries da sessão. O resultado sai alinhado a `current`.

    - Só contam séries feitas, sem aquecimento, com reps > 0 e carga > 0.
    - Bater é superar estritamente a melhor marca anterior do exercício, em cada tipo.
    - Sem histórico válido do exercício (primeira vez), não há recorde.
    - Série acima do teto de reps do 1RM não compete no 1RM; carga e volume continuam valendo. Sem marca
      anterior de 1RM válida (só séries acima do teto), não há selo de 1RM.
    - Em cada tipo, só a melhor série da sessão leva o selo; no empate fica a de menor `set_no`.
    """
    prior: dict[str, dict[RecordKind, Decimal]] = {}
    for s in previous:
        if not _is_record_candidate(s):
            continue
        marks = prior.setdefault(s.exercise_id, {})
        for kind, value in _record_marks(s).items():
            if kind not in marks or value > marks[kind]:
                marks[kind] = value

    # a melhor série da sessão em cada tipo, por exercício: (valor, índice em `current`)
    winners: dict[tuple[str, RecordKind], tuple[Decimal, int]] = {}
    for i, s in enumerate(current):
        if not _is_record_candidate(s) or s.exercise_id not in prior:
            continue
        for kind, value in _record_marks(s).items():
            before = prior[s.exercise_id].get(kind)
            if before is None or value <= before:
                continue
            key = (s.exercise_id, kind)
            held = winners.get(key)
            if held is None or value > held[0] or (value == held[0] and s.set_no < current[held[1]].set_no):
                winners[key] = (value, i)

    out: list[set[RecordKind]] = [set() for _ in current]
    for (_, kind), (_, i) in winners.items():
        out[i].add(kind)
    return [tuple(k for k in RECORD_KINDS if k in found) for found in out]


def best_sets(sets: Iterable[WorkoutSet]) -> dict[str, tuple[WorkoutSet, Decimal]]:
    """Por exercício, a série com maior 1RM estimado (a candidata a recorde). Série sem 1RM fica fora."""
    best: dict[str, tuple[WorkoutSet, Decimal]] = {}
    for s in sets:
        if not _is_work_set(s):
            continue
        assert s.reps is not None and s.load_kg is not None
        e1rm = epley_1rm(s.load_kg, s.reps)
        if e1rm is None:
            continue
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
