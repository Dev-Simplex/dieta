"""Saldo do dia (plano, seção 6.3) e aderência (6.7).

consumido = status comido / ajustado / extra
previsto  = planejado ainda pendente
restante  = meta − consumido − previsto
sobra_se_pular = meta − consumido
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from .nutrients import Resolver, entry_nutrients
from .types import ZERO, DayBalance, Entry, Nutrients, Signal

CONSUMED = frozenset({"eaten_as_planned", "adjusted", "extra"})
PENDING = frozenset({"planned"})
FROM_PLAN = frozenset({"planned", "eaten_as_planned", "adjusted", "skipped"})
DONE = frozenset({"eaten_as_planned", "adjusted"})

TRACKED = ("kcal", "carb_g", "protein_g", "fat_g")


def entry_consumed(entry: Entry, resolver: Resolver) -> Nutrients:
    if entry.status not in CONSUMED or entry.consumed_grams is None:
        return Nutrients()
    return entry_nutrients(entry.consumed_grams, resolver, entry.food_id, entry.recipe_id)


def entry_pending(entry: Entry, resolver: Resolver) -> Nutrients:
    if entry.status not in PENDING or entry.planned_grams is None:
        return Nutrients()
    return entry_nutrients(entry.planned_grams, resolver, entry.food_id, entry.recipe_id)


def signals(
    target: Nutrients, remaining: Nutrients, tolerance_pct: Decimal = Decimal("2")
) -> tuple[Signal, ...]:
    """Um sinal por nutriente: dentro da tolerância (ok), falta (under) ou estourou (over)."""
    out = []
    for name in TRACKED:
        goal = getattr(target, name)
        delta = getattr(remaining, name)
        tol = abs(goal) * tolerance_pct / Decimal(100)
        if delta < -tol:
            state = "over"
        elif delta > tol:
            state = "under"
        else:
            state = "ok"
        out.append(Signal(nutrient=name, state=state, delta=delta))
    return tuple(out)


def day_balance(target: Nutrients, entries: Iterable[Entry], resolver: Resolver) -> DayBalance:
    entries = list(entries)
    consumed = Nutrients.total([entry_consumed(e, resolver) for e in entries])
    pending = Nutrients.total([entry_pending(e, resolver) for e in entries])
    remaining = target - consumed - pending
    remaining_if_skip = target - consumed
    return DayBalance(
        target=target,
        consumed=consumed,
        pending=pending,
        remaining=remaining,
        remaining_if_skip=remaining_if_skip,
        has_estimates=any(e.estimated and e.status in CONSUMED for e in entries),
        signals=signals(target, remaining),
    )


def can_i_eat(balance: DayBalance, extra: Nutrients) -> tuple[bool, Nutrients]:
    """ "Cabe?": o que sobraria (sem contar o previsto) se comesse `extra` agora."""
    after = balance.remaining_if_skip - extra
    fits = all(getattr(after, n) >= ZERO for n in TRACKED)
    return fits, after


def adherence(entries: Iterable[Entry]) -> tuple[int, int, Decimal]:
    """(cumpridas, planejadas, %) — refeições planejadas que foram comidas como planejado ou ajustadas."""
    planned = [e for e in entries if e.status in FROM_PLAN]
    done = [e for e in planned if e.status in DONE]
    pct = Decimal(len(done)) * 100 / Decimal(len(planned)) if planned else ZERO
    return len(done), len(planned), pct
