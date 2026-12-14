from decimal import Decimal

import pytest

from app.motor import equivalent_grams

from .helpers import approx, food

D = Decimal


def test_swap_by_carb_keeps_reference_macro():
    mandioca = food("Mandioca", 125, 30.1, 0.6, 0.3, group="tuberculos")
    batata = food("Batata inglesa", 52, 11.9, 1.2, 0, group="tuberculos")
    s = equivalent_grams(mandioca, D("200"), batata, "carb")
    assert approx(s.grams, "505.882", "0.001")
    assert s.same_group
    # 505.88 g de batata ≈ 263.06 kcal vs 250 da mandioca
    assert approx(s.delta.kcal, "13.06", "0.01")
    assert approx(s.delta.carb_g, "0", "0.0001")
    assert approx(s.delta.protein_g, "4.87", "0.01")


def test_swap_by_protein_across_groups_flags_it():
    frango = food("Peito de frango", 159, 0, 32, 2.5, group="prot_magra")
    patinho = food("Patinho", 219, 0, 35.9, 7.3, group="prot_gorda")
    s = equivalent_grams(frango, D("150"), patinho, "protein")
    assert approx(s.grams, "133.705", "0.001")
    assert not s.same_group
    assert s.delta.fat_g > 0 and s.delta.kcal > 0


def test_candidate_without_reference_macro_is_rejected():
    arroz = food("Arroz", 128, 28.1, 2.5, 0.2)
    banha = food("Banha", 902, 0, 0, 100)
    with pytest.raises(ValueError):
        equivalent_grams(arroz, D("100"), banha, "carb")
    with pytest.raises(ValueError):
        equivalent_grams(banha, D("10"), arroz, "carb")
