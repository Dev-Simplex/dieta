"""Corpo (plano, seção 6.5): tendência de peso por EMA e % de gordura pela Marinha.

Sem gasto adaptativo: a tendência é só leitura, não altera meta.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .types import Sex

ALPHA = Decimal("0.1")


def ema_trend(points: list[tuple[date, Decimal]], alpha: Decimal = ALPHA) -> list[tuple[date, Decimal]]:
    """Média móvel exponencial sobre pesagens ordenadas por data. Primeira pesagem inicia a série."""
    ordered = sorted(points, key=lambda p: p[0])
    out: list[tuple[date, Decimal]] = []
    trend: Decimal | None = None
    for day, kg in ordered:
        trend = kg if trend is None else alpha * kg + (Decimal(1) - alpha) * trend
        out.append((day, trend))
    return out


def weekly_change(trend: list[tuple[date, Decimal]]) -> Decimal | None:
    """Variação da tendência nos últimos 7 dias (última − mais recente até 7 dias antes)."""
    if len(trend) < 2:
        return None
    last_day, last = trend[-1]
    cutoff = last_day - timedelta(days=7)
    earlier = [t for d, t in trend if d <= cutoff]
    if not earlier:
        return None
    return last - earlier[-1]


def navy_body_fat(
    sex: Sex, height_cm: Decimal, neck_cm: Decimal, waist_cm: Decimal, hips_cm: Decimal | None = None
) -> Decimal:
    """Fórmula da Marinha dos EUA (Hodgdon & Beckett, 1984), medidas em cm.

    Homem: cintura no umbigo (abdômen). Mulher: cintura mais estreita + quadril.
    Resultado com 1 casa decimal.
    """
    h, n, w = float(height_cm), float(neck_cm), float(waist_cm)
    if sex == "male":
        if w <= n:
            raise ValueError("cintura precisa ser maior que o pescoço")
        bf = 495 / (1.0324 - 0.19077 * math.log10(w - n) + 0.15456 * math.log10(h)) - 450
    else:
        if hips_cm is None:
            raise ValueError("fórmula feminina exige o quadril")
        q = float(hips_cm)
        if w + q <= n:
            raise ValueError("cintura + quadril precisa ser maior que o pescoço")
        bf = 495 / (1.29579 - 0.35004 * math.log10(w + q - n) + 0.22100 * math.log10(h)) - 450
    return Decimal(str(bf)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
