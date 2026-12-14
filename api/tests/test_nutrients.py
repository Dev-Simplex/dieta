from decimal import Decimal

import pytest

from app.motor import Nutrients, entry_nutrients, food_nutrients, recipe_nutrients, recipe_per100

from .helpers import food, recipe, resolver

D = Decimal


def test_food_nutrients_is_per100_times_grams():
    ovo = food("Ovo inteiro", 146, 0.6, 13.3, 9.5, fiber=0)
    n = food_nutrients(ovo, D("120"))
    assert (n.carb_g, n.protein_g, n.fat_g, n.kcal) == (D("0.72"), D("15.96"), D("11.4"), D("175.2"))
    assert n.missing == frozenset({"sodium_mg"})


def test_missing_nutrient_is_flagged_not_zeroed():
    sem_fibra = food("X", 100, 10, 10, 10)  # fiber None
    com_fibra = food("Y", 100, 10, 10, 10, fiber=5)
    total = Nutrients.total([food_nutrients(sem_fibra, D("100")), food_nutrients(com_fibra, D("100"))])
    assert total.fiber_g == D("5")
    assert "fiber_g" in total.missing


def test_total_of_nothing_is_zero_without_flags():
    t = Nutrients.total([])
    assert t.kcal == 0 and t.fiber_g is None and t.missing == frozenset()


def test_subtraction_for_balance():
    meta = Nutrients(kcal=D("2000"), carb_g=D("200"), protein_g=D("150"), fat_g=D("60"), fiber_g=D("30"))
    comido = Nutrients.per100(500, 50, 40, 10, fiber_g=None)
    r = meta - comido
    assert (r.kcal, r.carb_g, r.protein_g, r.fat_g) == (D("1500"), D("150"), D("110"), D("50"))
    assert r.fiber_g == D("30") and "fiber_g" in r.missing


def test_recipe_per100_normalizes_by_yield():
    arroz_cru = food("Arroz cru", 360, 78, 7, 0.5, id="arroz_cru")
    oleo = food("Óleo", 884, 0, 0, 100, id="oleo")
    # 100 g de arroz cru + 5 g de óleo rendem 250 g cozidos
    r = recipe("Arroz de panela", [("food", "arroz_cru", 100), ("food", "oleo", 5)], yield_g=250)
    res = resolver(arroz_cru, oleo, recipes=[r])
    p100 = recipe_per100(r, res)
    # (360 + 44.2) / 2.5
    assert p100.kcal == D("161.68")
    assert p100.carb_g == D("31.2")
    assert p100.fat_g == D("2.2")


def test_recipe_without_yield_uses_sum_of_items():
    a = food("A", 100, 10, 0, 0, id="a")
    b = food("B", 300, 0, 30, 0, id="b")
    r = recipe("Mix", [("food", "a", 50), ("food", "b", 50)])
    p100 = recipe_per100(r, resolver(a, b, recipes=[r]))
    assert p100.kcal == D("200") and p100.carb_g == D("5") and p100.protein_g == D("15")


def test_recipe_inside_recipe():
    frango = food("Frango", 159, 0, 32, 2.5, id="frango")
    molho = recipe("Molho", [("food", "frango", 200)], yield_g=200, id="molho")
    prato = recipe("Prato", [("recipe", "molho", 100), ("food", "frango", 100)], yield_g=200, id="prato")
    res = resolver(frango, recipes=[molho, prato])
    assert recipe_per100(prato, res).protein_g == D("32")
    assert recipe_nutrients(prato, D("50"), res).protein_g == D("16")


def test_recipe_cycle_is_detected():
    a = recipe("A", [("recipe", "b", 100)], id="a")
    b = recipe("B", [("recipe", "a", 100)], id="b")
    with pytest.raises(ValueError, match="cíclica"):
        recipe_per100(a, resolver(recipes=[a, b]))


def test_entry_nutrients_dispatch():
    f = food("Banana", 92, 23.8, 1.4, 0.1, id="banana")
    res = resolver(f)
    assert entry_nutrients(D("70"), res, food_id="banana").kcal == D("64.4")
    with pytest.raises(ValueError):
        entry_nutrients(D("70"), res)
