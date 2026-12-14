"""Substituição por grupo (plano, seção 6.4).

gramas do candidato = gramas × (macro de referência do item ÷ macro de referência do candidato).
Devolve o delta em kcal e nos outros macros. Fora do grupo, mostra a diferença e
deixa a pessoa decidir (same_group = False). Regra determinística, não IA.
"""

from __future__ import annotations

from decimal import Decimal

from .nutrients import food_nutrients
from .types import Food, Macro, Substitution


def equivalent_grams(item: Food, item_grams: Decimal, candidate: Food, reference: Macro) -> Substitution:
    ref_item = item.per100.macro(reference)
    ref_cand = candidate.per100.macro(reference)
    if ref_cand <= 0:
        raise ValueError(f"{candidate.name} não tem {reference} para servir de referência")
    if ref_item <= 0:
        raise ValueError(f"{item.name} não tem {reference}; escolha outro macro de referência")
    grams = item_grams * ref_item / ref_cand
    delta = food_nutrients(candidate, grams) - food_nutrients(item, item_grams)
    same_group = item.group_id is not None and item.group_id == candidate.group_id
    return Substitution(grams=grams, delta=delta, same_group=same_group)
