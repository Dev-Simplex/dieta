"""Motor nutricional: função pura do banco. O front só renderiza; o Hermes só interpreta."""

from .balance import adherence, can_i_eat, day_balance
from .body import ema_trend, navy_body_fat, weekly_change
from .nutrients import (
    DictResolver,
    Resolver,
    entry_nutrients,
    food_nutrients,
    recipe_nutrients,
    recipe_per100,
)
from .substitute import equivalent_grams
from .targets import bmr_harris, bmr_katch, bmr_mifflin, compute_targets, macros_from_percent
from .training import (
    ProgressionRule,
    ProgressionSuggestion,
    best_sets,
    epley_1rm,
    session_volume,
    suggest_progression,
    volume_by_muscle,
)
from .types import (
    DayBalance,
    Entry,
    Food,
    Goal,
    Nutrients,
    Profile,
    Recipe,
    RecipeItem,
    Signal,
    Substitution,
    Targets,
    WorkoutSet,
)

__all__ = [
    "DayBalance",
    "DictResolver",
    "Entry",
    "Food",
    "Goal",
    "Nutrients",
    "Profile",
    "ProgressionRule",
    "ProgressionSuggestion",
    "Recipe",
    "RecipeItem",
    "Resolver",
    "Signal",
    "Substitution",
    "Targets",
    "WorkoutSet",
    "adherence",
    "best_sets",
    "bmr_harris",
    "bmr_katch",
    "bmr_mifflin",
    "can_i_eat",
    "compute_targets",
    "day_balance",
    "ema_trend",
    "entry_nutrients",
    "epley_1rm",
    "equivalent_grams",
    "food_nutrients",
    "macros_from_percent",
    "navy_body_fat",
    "recipe_nutrients",
    "recipe_per100",
    "session_volume",
    "suggest_progression",
    "volume_by_muscle",
    "weekly_change",
]
