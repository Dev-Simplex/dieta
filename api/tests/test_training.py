from decimal import Decimal

import pytest

from app.motor import (
    TETO_REPS_1RM,
    ProgressionRule,
    WorkoutSet,
    best_sets,
    brzycki_1rm,
    epley_1rm,
    session_records,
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
    assert epley_1rm(D("100"), 12) == D("140")  # no teto ainda há estimativa
    assert epley_1rm(D("100"), 13) is None  # acima do teto, não
    assert epley_1rm(D("50"), 27) is None
    with pytest.raises(ValueError):
        epley_1rm(D("60"), 0)


def test_brzycki():
    assert brzycki_1rm(D("100"), 10).quantize(D("0.1")) == D("133.3")  # 100 × 36 ÷ 27
    assert brzycki_1rm(D("100"), 1) == D("100")
    assert brzycki_1rm(D("100"), 12) == D("144")  # 100 × 36 ÷ 25: no teto ainda há estimativa
    assert brzycki_1rm(D("100"), 13) is None
    assert brzycki_1rm(D("100"), 36) is None  # antes dava 3.600 kg; acima do teto não há 1RM
    assert brzycki_1rm(D("100"), 37) is None
    assert brzycki_1rm(D("100"), 50) is None
    with pytest.raises(ValueError):
        brzycki_1rm(D("100"), 0)


def test_teto_de_reps_do_1rm_e_12():
    assert TETO_REPS_1RM == 12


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


# ---- recordes por série (issue #2) -------------------------------------------------------------


def test_records_beats_everything():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 8, "82.5")]
    assert session_records(antes, agora) == [("load", "one_rm", "volume")]


def test_records_only_volume():
    # antes 80×8: 640 de volume, 1RM 101,3; agora 70×10: 700 de volume, 1RM 93,3
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 10, 70)]
    assert session_records(antes, agora) == [("volume",)]


def test_records_tie_is_not_a_record():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 8, 80)]
    assert session_records(antes, agora) == [()]


def test_records_first_time_has_no_badge():
    assert session_records([], [s("supino", 1, 8, 80)]) == [()]
    # histórico só de outro exercício também não conta
    assert session_records([s("remada", 1, 8, 60)], [s("supino", 1, 8, 80)]) == [()]


def test_records_two_beat_only_the_best_gets_the_badge():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 8, "82.5"), s("supino", 2, 8, 85)]
    assert session_records(antes, agora) == [(), ("load", "one_rm", "volume")]


def test_records_badge_migrates_to_the_better_later_set():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 8, 85), s("supino", 2, 8, 90)]
    assert session_records(antes, agora) == [(), ("load", "one_rm", "volume")]


def test_records_tie_inside_session_keeps_lowest_set_no():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 2, 8, 85), s("supino", 1, 8, 85)]
    assert session_records(antes, agora) == [(), ("load", "one_rm", "volume")]
    agora = [s("supino", 1, 8, 85), s("supino", 2, 8, 85)]
    assert session_records(antes, agora) == [("load", "one_rm", "volume"), ()]


def test_records_types_can_go_to_different_sets():
    # série 1: mais carga (90×5: volume 450, 1RM 105); série 2: mais volume (70×12: 840, 1RM 98)
    antes = [s("supino", 1, 8, 80)]  # carga 80, 1RM 101,3, volume 640
    agora = [s("supino", 1, 5, 90), s("supino", 2, 12, 70)]
    assert session_records(antes, agora) == [("load", "one_rm"), ("volume",)]


def test_records_ignore_warmup_and_undone_sets():
    antes = [s("supino", 1, 8, 80)]
    agora = [
        s("supino", 1, 8, 100, is_warmup=True),
        s("supino", 2, 8, 100, done=False),
        s("supino", 3, 8, 82),
    ]
    assert session_records(antes, agora) == [(), (), ("load", "one_rm", "volume")]


def test_records_previous_warmup_and_undone_do_not_set_the_mark():
    antes = [s("supino", 1, 8, 200, is_warmup=True), s("supino", 2, 8, 200, done=False), s("supino", 3, 8, 80)]
    assert session_records(antes, [s("supino", 1, 8, 82)]) == [("load", "one_rm", "volume")]
    # sem nenhuma série válida antes, é a primeira vez
    assert session_records(antes[:2], [s("supino", 1, 8, 82)]) == [()]


def test_records_zero_load_or_reps_do_not_count():
    antes = [s("supino", 1, 8, 80)]
    agora = [s("supino", 1, 0, 100), s("supino", 2, 8, 0), WorkoutSet("supino", 3, reps=8, load_kg=None)]
    assert session_records(antes, agora) == [(), (), ()]
    # carga 0 no histórico não cria marca: a primeira série com carga é a primeira vez
    assert session_records([s("barra", 1, 10, 0)], [s("barra", 1, 10, 5)]) == [()]


def test_records_are_per_exercise():
    antes = [s("supino", 1, 8, 80), s("remada", 1, 8, 60)]
    agora = [s("supino", 1, 8, 80), s("remada", 1, 8, 62)]
    assert session_records(antes, agora) == [(), ("load", "one_rm", "volume")]


# ---- teto de repetições do 1RM (issue #12) ------------------------------------------------


def test_records_high_reps_get_no_one_rm_badge_but_volume_counts():
    # antes 80×5 (carga 80, 1RM 93,3, volume 400); agora 50×27: Epley sem teto daria 95 e bateria o 1RM
    antes = [s("supino", 1, 5, 80)]
    agora = [s("supino", 1, 27, 50)]
    assert session_records(antes, agora) == [("volume",)]  # 1350 > 400; carga 50 < 80; sem 1RM


def test_records_high_reps_can_still_beat_load():
    antes = [s("supino", 1, 5, 80)]
    agora = [s("supino", 1, 15, 90)]
    assert session_records(antes, agora) == [("load", "volume")]


def test_records_one_rm_without_valid_prior_mark_gets_no_one_rm_badge():
    # antes só 40×15 (carga 40, volume 600, sem 1RM); agora 60×8 (carga 60, volume 480, 1RM 76)
    antes = [s("supino", 1, 15, 40)]
    agora = [s("supino", 1, 8, 60)]
    assert session_records(antes, agora) == [("load",)]  # sem volume (480 < 600) e sem 1RM


def test_records_one_rm_at_the_ceiling_still_competes():
    antes = [s("supino", 1, 12, 80)]
    agora = [s("supino", 1, 12, 82)]
    assert session_records(antes, agora) == [("load", "one_rm", "volume")]
    assert session_records(antes, [s("supino", 1, 13, 82)]) == [("load", "volume")]


def test_best_sets_ignores_sets_above_the_ceiling():
    sets = [s("supino", 1, 15, 100), s("supino", 2, 8, 60), s("remada", 1, 20, 40)]
    best = best_sets(sets)
    assert best["supino"][0].set_no == 2
    assert "remada" not in best  # só séries de 15 reps ou mais: fora da lista
