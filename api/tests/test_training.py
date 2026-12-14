from decimal import Decimal

import pytest

from app.motor import WorkoutSet, best_sets, epley_1rm, session_volume, volume_by_muscle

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
