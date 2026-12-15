from decimal import Decimal

import pytest

from app.motor import (
    ProgressionRule,
    WorkoutSet,
    best_sets,
    epley_1rm,
    session_volume,
    suggest_progression,
    volume_by_muscle,
)

D = Decimal


def s(ex, n, reps, load, **p) -> WorkoutSet:
    return WorkoutSet(exercise_id=ex, set_no=n, reps=reps, load_kg=D(str(load)), **p)


def test_epley():
    assert epley_1rm(D("100"), 1) == D("100")
    assert epley_1rm(D("60"), 8) == D("76")
    with pytest.raises(ValueError):
        epley_1rm(D("60"), 0)


def test_volume_ignores_warmup_and_undone():
    sets = [s("supino", 1, 10, 40, is_warmup=True), s("supino", 2, 8, 60), s("supino", 3, 8, 60, done=False)]
    assert session_volume(sets) == D("480")


def test_volume_by_muscle_groups_unknown_as_outros():
    sets = [s("supino", 1, 8, 60), s("agacho", 1, 5, 100), s("misterio", 1, 10, 10)]
    v = volume_by_muscle(sets, {"supino": "peito", "agacho": "pernas"})
    assert v == {"peito": D("480"), "pernas": D("500"), "outros": D("100")}


def test_best_sets_picks_highest_estimated_1rm():
    sets = [s("supino", 1, 10, 50), s("supino", 2, 5, 70), s("supino", 3, 12, 40, is_warmup=True)]
    best = best_sets(sets)
    chosen, e1rm = best["supino"]
    assert chosen.set_no == 2
    assert approx_equal(e1rm, D("81.6667"))


def approx_equal(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) < D("0.001")


def feitas(n, reps, load):
    return [s("supino", i + 1, reps, load) for i in range(n)]


def test_progression_first_session_has_no_load():
    sug = suggest_progression(ProgressionRule(kind="linear", target_sets=3, target_reps=10), [])
    assert (sug.action, sug.sets, sug.reps, sug.load_kg) == ("repeat", 3, 10, None)


def test_progression_none_repeats_last_load():
    sug = suggest_progression(ProgressionRule(kind="none", target_sets=3, target_reps=10), feitas(3, 10, 60))
    assert (sug.action, sug.load_kg) == ("repeat", D("60"))


def test_progression_linear_adds_load_only_when_all_sets_hit_target():
    regra = ProgressionRule(kind="linear", target_sets=3, target_reps=10, load_step_kg=D("2.5"))
    bateu = suggest_progression(regra, feitas(3, 10, 60))
    assert (bateu.action, bateu.load_kg, bateu.sets, bateu.reps) == ("add_load", D("62.5"), 3, 10)
    faltou = suggest_progression(regra, [*feitas(2, 10, 60), s("supino", 3, 9, 60)])
    assert (faltou.action, faltou.load_kg) == ("repeat", D("60"))
    poucas = suggest_progression(regra, feitas(2, 10, 60))
    assert poucas.action == "repeat"


def test_progression_double_climbs_reps_then_load():
    regra = ProgressionRule(kind="double", target_sets=3, target_reps=8, rep_min=8, rep_max=10)
    sobe_rep = suggest_progression(regra, feitas(3, 8, 60))
    assert (sobe_rep.action, sobe_rep.reps, sobe_rep.load_kg) == ("add_reps", 9, D("60"))
    teto = suggest_progression(regra, feitas(3, 10, 60))
    assert (teto.action, teto.reps, teto.load_kg) == ("add_load", 8, D("62.5"))


def test_progression_triple_reps_then_sets_then_load():
    regra = ProgressionRule(
        kind="triple", target_sets=3, target_reps=8, rep_min=8, rep_max=10, set_min=3, set_max=4
    )
    reps = suggest_progression(regra, feitas(3, 8, 60))
    assert (reps.action, reps.sets, reps.reps) == ("add_reps", 3, 9)
    serie = suggest_progression(regra, feitas(3, 10, 60))
    assert (serie.action, serie.sets, serie.reps, serie.load_kg) == ("add_set", 4, 8, D("60"))
    carga = suggest_progression(regra, feitas(4, 10, 60))
    assert (carga.action, carga.sets, carga.reps, carga.load_kg) == ("add_load", 3, 8, D("62.5"))


def test_progression_ignores_warmup_and_undone_sets():
    regra = ProgressionRule(kind="linear", target_sets=2, target_reps=10)
    sets = [s("supino", 1, 10, 20, is_warmup=True), *feitas(2, 10, 60), s("supino", 4, 3, 90, done=False)]
    sug = suggest_progression(regra, sets)
    assert (sug.action, sug.load_kg) == ("add_load", D("62.5"))
