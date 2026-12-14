"""Meta diária (plano, seção 6.1).

bmr pela fórmula escolhida × fator de atividade fixo ± ajuste, ou valor
sobrescrito. Macros por % ou por g/kg. Nada adaptativo (decisão de produto).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .types import HUNDRED, KCAL_PER_G, ZERO, Goal, Profile, Sex, Targets


def age_on(birth_date: date, on: date) -> int:
    years = on.year - birth_date.year
    if (on.month, on.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def bmr_mifflin(sex: Sex, weight_kg: Decimal, height_cm: Decimal, age: int) -> Decimal:
    """Mifflin-St Jeor (1990)."""
    base = Decimal("10") * weight_kg + Decimal("6.25") * height_cm - Decimal("5") * age
    return base + (Decimal("5") if sex == "male" else Decimal("-161"))


def bmr_harris(sex: Sex, weight_kg: Decimal, height_cm: Decimal, age: int) -> Decimal:
    """Harris-Benedict revisada (Roza & Shizgal, 1984)."""
    if sex == "male":
        a, b, c, e = Decimal("88.362"), Decimal("13.397"), Decimal("4.799"), Decimal("5.677")
    else:
        a, b, c, e = Decimal("447.593"), Decimal("9.247"), Decimal("3.098"), Decimal("4.330")
    return a + b * weight_kg + c * height_cm - e * age


def bmr_katch(weight_kg: Decimal, body_fat_pct: Decimal) -> Decimal:
    """Katch-McArdle: precisa do % de gordura."""
    lean = weight_kg * (Decimal(1) - body_fat_pct / HUNDRED)
    return Decimal("370") + Decimal("21.6") * lean


def compute_targets(goal: Goal, profile: Profile, on: date) -> Targets:
    age = age_on(profile.birth_date, on)
    if goal.bmr_formula == "mifflin":
        bmr = bmr_mifflin(profile.sex, goal.weight_kg, profile.height_cm, age)
    elif goal.bmr_formula == "harris":
        bmr = bmr_harris(profile.sex, goal.weight_kg, profile.height_cm, age)
    elif goal.bmr_formula == "katch":
        if goal.body_fat_pct is None:
            raise ValueError("Katch-McArdle exige % de gordura")
        bmr = bmr_katch(goal.weight_kg, goal.body_fat_pct)
    else:
        raise ValueError(f"fórmula desconhecida: {goal.bmr_formula}")

    tdee = bmr * goal.activity_factor
    computed = tdee * (Decimal(1) + goal.adjustment_pct / HUNDRED) + Decimal(goal.adjustment_kcal)
    overridden = goal.target_kcal_override is not None
    kcal = goal.target_kcal_override if overridden else computed

    if goal.split_mode == "percent":
        if goal.carb_pct is None or goal.protein_pct is None or goal.fat_pct is None:
            raise ValueError("divisão por % exige os três percentuais")
        carb = kcal * goal.carb_pct / HUNDRED / KCAL_PER_G["carb"]
        protein = kcal * goal.protein_pct / HUNDRED / KCAL_PER_G["protein"]
        fat = kcal * goal.fat_pct / HUNDRED / KCAL_PER_G["fat"]
    elif goal.split_mode == "g_per_kg":
        if goal.protein_g_per_kg is None or goal.fat_g_per_kg is None:
            raise ValueError("divisão por g/kg exige proteína e gordura em g/kg")
        protein = goal.weight_kg * goal.protein_g_per_kg
        fat = goal.weight_kg * goal.fat_g_per_kg
        carb = (kcal - protein * KCAL_PER_G["protein"] - fat * KCAL_PER_G["fat"]) / KCAL_PER_G["carb"]
        carb = max(carb, ZERO)
    else:
        raise ValueError(f"modo de divisão desconhecido: {goal.split_mode}")

    return Targets(
        bmr=bmr,
        tdee=tdee,
        computed_kcal=computed,
        kcal=kcal,
        overridden=overridden,
        carb_g=carb,
        protein_g=protein,
        fat_g=fat,
        fiber_g=goal.fiber_g,
        water_ml=goal.water_ml,
    )


def macros_from_percent(
    kcal: Decimal, carb_pct: Decimal, protein_pct: Decimal, fat_pct: Decimal
) -> tuple[Decimal, Decimal, Decimal]:
    """Atalho usado pelo teste de paridade e pela tela de metas (sem perfil)."""
    return (
        kcal * carb_pct / HUNDRED / KCAL_PER_G["carb"],
        kcal * protein_pct / HUNDRED / KCAL_PER_G["protein"],
        kcal * fat_pct / HUNDRED / KCAL_PER_G["fat"],
    )
