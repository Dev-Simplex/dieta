from decimal import Decimal

import pytest

from app.motor import Goal, Profile, bmr_harris, bmr_katch, bmr_mifflin, compute_targets, macros_from_percent
from app.motor.targets import age_on

from .helpers import approx, d

D = Decimal


def test_age_on_before_and_after_birthday():
    assert age_on(d("1995-06-15"), d("2026-06-14")) == 30
    assert age_on(d("1995-06-15"), d("2026-06-15")) == 31


def test_mifflin_male_and_female():
    # 10w + 6.25h − 5a + 5  |  … − 161
    assert bmr_mifflin("male", D("105"), D("184"), 31) == D("2050")
    assert bmr_mifflin("female", D("73"), D("170"), 29) == D("1486.5")


def test_harris_revised_reproduces_the_sheet_header():
    # Valores de referência conferidos contra uma planilha de dieta: a TMB de
    # Harris-Benedict revisada reproduz os dois números.
    assert approx(bmr_harris("male", D("105"), D("184"), 31), "2202.1", "0.05")
    assert approx(bmr_harris("female", D("73"), D("170"), 29), "1523.7", "0.05")


def test_katch():
    # 370 + 21.6 × massa magra
    assert bmr_katch(D("100"), D("25")) == D("1990")


def test_targets_percent_split_without_override():
    profile = Profile(sex="male", height_cm=D("184"), birth_date=d("1995-01-01"))
    goal = Goal(
        weight_kg=D("105"),
        activity_factor=D("1.7"),
        adjustment_kcal=-500,
        split_mode="percent",
        carb_pct=D("40"),
        protein_pct=D("40"),
        fat_pct=D("20"),
    )
    t = compute_targets(goal, profile, d("2026-09-07"))
    assert t.bmr == D("2050")
    assert t.tdee == D("3485")
    assert t.computed_kcal == D("2985")
    assert t.kcal == D("2985") and not t.overridden
    assert t.carb_g == D("298.5")
    assert t.protein_g == D("298.5")
    assert approx(t.fat_g, "66.333", "0.001")


def test_targets_override_keeps_formula_visible():
    profile = Profile(sex="male", height_cm=D("184"), birth_date=d("1995-01-01"))
    goal = Goal(
        weight_kg=D("105"),
        activity_factor=D("1.7"),
        target_kcal_override=D("2202.1"),
        carb_pct=D("40"),
        protein_pct=D("40"),
        fat_pct=D("20"),
    )
    t = compute_targets(goal, profile, d("2026-09-07"))
    assert t.overridden and t.kcal == D("2202.1")
    assert t.computed_kcal == D("3485")  # o que a fórmula daria continua visível
    assert t.carb_g == D("220.21")
    assert approx(t.fat_g, "48.936", "0.001")


def test_targets_pct_adjustment():
    profile = Profile(sex="female", height_cm=D("170"), birth_date=d("1997-01-01"))
    goal = Goal(
        weight_kg=D("73"),
        activity_factor=D("1.5"),
        adjustment_pct=D("-20"),
        carb_pct=D("30"),
        protein_pct=D("40"),
        fat_pct=D("30"),
    )
    t = compute_targets(goal, profile, d("2026-09-07"))
    assert t.computed_kcal == t.tdee * D("0.8")


def test_targets_g_per_kg_split():
    profile = Profile(sex="male", height_cm=D("184"), birth_date=d("1995-01-01"))
    goal = Goal(
        weight_kg=D("100"),
        activity_factor=D("1"),
        target_kcal_override=D("2000"),
        split_mode="g_per_kg",
        protein_g_per_kg=D("2"),
        fat_g_per_kg=D("0.8"),
    )
    t = compute_targets(goal, profile, d("2026-09-07"))
    assert t.protein_g == D("200")
    assert t.fat_g == D("80")
    # (2000 − 800 − 720) / 4
    assert t.carb_g == D("120")


def test_targets_g_per_kg_never_negative_carb():
    profile = Profile(sex="male", height_cm=D("184"), birth_date=d("1995-01-01"))
    goal = Goal(
        weight_kg=D("100"),
        activity_factor=D("1"),
        target_kcal_override=D("1000"),
        split_mode="g_per_kg",
        protein_g_per_kg=D("2"),
        fat_g_per_kg=D("1"),
    )
    assert compute_targets(goal, profile, d("2026-09-07")).carb_g == D("0")


def test_katch_requires_body_fat():
    profile = Profile(sex="male", height_cm=D("184"), birth_date=d("1995-01-01"))
    goal = Goal(
        weight_kg=D("100"), bmr_formula="katch", carb_pct=D("40"), protein_pct=D("40"), fat_pct=D("20")
    )
    with pytest.raises(ValueError):
        compute_targets(goal, profile, d("2026-09-07"))


def test_macros_from_percent_matches_sheet():
    c, p, f = macros_from_percent(D("1608"), D("30"), D("40"), D("30"))
    assert (c, p, f) == (D("120.6"), D("160.8"), D("53.6"))
