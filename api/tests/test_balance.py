from decimal import Decimal

from app.motor import Nutrients, adherence, can_i_eat, day_balance

from .helpers import entry, food, resolver

D = Decimal

ARROZ = food("Arroz branco", 128, 28.1, 2.5, 0.2, fiber=1.6, id="arroz")
FRANGO = food("Peito de frango", 159, 0, 32, 2.5, fiber=0, id="frango")
BANHA = food("Banha", 902, 0, 0, 100, fiber=0, id="banha")
RES = resolver(ARROZ, FRANGO, BANHA)
META = Nutrients(kcal=D("2000"), carb_g=D("200"), protein_g=D("200"), fat_g=D("44.4"))


def test_planned_only_is_pending_not_consumed():
    b = day_balance(
        META, [entry("planned", "arroz", planned=200), entry("planned", "frango", planned=150)], RES
    )
    assert b.consumed.kcal == 0
    assert b.pending.kcal == D("494.5")  # 256 + 238.5
    assert b.remaining.kcal == D("1505.5")
    assert b.remaining_if_skip.kcal == D("2000")


def test_eaten_as_planned_moves_to_consumed():
    b = day_balance(META, [entry("eaten_as_planned", "arroz", planned=200, consumed=200)], RES)
    assert b.consumed.kcal == D("256") and b.pending.kcal == 0
    assert b.remaining.kcal == b.remaining_if_skip.kcal == D("1744")


def test_adjusted_uses_consumed_grams():
    b = day_balance(META, [entry("adjusted", "arroz", planned=200, consumed=150)], RES)
    assert b.consumed.kcal == D("192")


def test_skipped_counts_nowhere():
    b = day_balance(META, [entry("skipped", "arroz", planned=200)], RES)
    assert b.consumed.kcal == 0 and b.pending.kcal == 0 and b.remaining.kcal == D("2000")


def test_extra_has_no_plan_and_counts_as_consumed():
    b = day_balance(META, [entry("extra", "banha", consumed=10)], RES)
    assert b.consumed.fat_g == D("10") and b.consumed.kcal == D("90.2")


def test_estimated_flag_bubbles_up_only_when_consumed():
    b = day_balance(META, [entry("extra", "banha", consumed=10, estimated=True)], RES)
    assert b.has_estimates
    b2 = day_balance(META, [entry("planned", "banha", planned=10, estimated=True)], RES)
    assert not b2.has_estimates


def test_signals_over_under_ok():
    meta = Nutrients(kcal=D("1000"), carb_g=D("100"), protein_g=D("100"), fat_g=D("30"))
    b = day_balance(
        meta,
        [
            entry("extra", "frango", consumed=400),  # 128 g prot: estourou proteína
            entry("extra", "arroz", consumed=350),  # 98.35 g carb: ok (dentro de 2 %)
        ],
        RES,
    )
    by = {s.nutrient: s for s in b.signals}
    assert by["protein_g"].state == "over" and by["protein_g"].delta < 0
    assert by["carb_g"].state == "ok"
    assert by["fat_g"].state == "under"  # 10.7 g de gordura em 30: faltam 19.3


def test_can_i_eat_uses_remaining_if_skip():
    b = day_balance(
        META, [entry("planned", "arroz", planned=200), entry("extra", "frango", consumed=100)], RES
    )
    fits, after = can_i_eat(b, Nutrients.per100(300, 30, 10, 5))
    assert fits
    assert after.kcal == D("2000") - D("159") - D("300")
    fits2, _ = can_i_eat(b, Nutrients.per100(0, 0, 0, 50))  # fat: 44.4 − 2.5 − 50 < 0
    assert not fits2


def test_adherence_counts_only_planned_origin():
    entries = [
        entry("eaten_as_planned", "arroz", planned=100, consumed=100),
        entry("adjusted", "arroz", planned=100, consumed=80),
        entry("skipped", "arroz", planned=100),
        entry("planned", "arroz", planned=100),
        entry("extra", "banha", consumed=5),
    ]
    done, total, pct = adherence(entries)
    assert (done, total, pct) == (2, 4, D("50"))
    assert adherence([]) == (0, 0, D("0"))
