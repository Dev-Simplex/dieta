from decimal import Decimal

import pytest

from app.motor import ema_trend, navy_body_fat, weekly_change

from .helpers import approx, d

D = Decimal


def test_ema_starts_at_first_weight_and_smooths():
    pts = [(d("2026-09-01"), D("105.0")), (d("2026-09-02"), D("104.0")), (d("2026-09-03"), D("106.0"))]
    t = ema_trend(pts)
    assert t[0][1] == D("105.0")
    assert t[1][1] == D("104.9")  # 0.1×104 + 0.9×105
    assert approx(t[2][1], "105.01", "0.0001")


def test_ema_sorts_by_date():
    pts = [(d("2026-09-03"), D("100")), (d("2026-09-01"), D("110"))]
    t = ema_trend(pts)
    assert [x[0] for x in t] == [d("2026-09-01"), d("2026-09-03")]
    assert t[0][1] == D("110")


def test_weekly_change_needs_a_point_at_least_7_days_back():
    pts = [(d("2026-09-01"), D("105")), (d("2026-09-05"), D("104"))]
    assert weekly_change(ema_trend(pts)) is None
    pts.append((d("2026-09-08"), D("104")))
    ch = weekly_change(ema_trend(pts))
    assert ch is not None and ch < 0


def test_navy_male_and_female_known_values():
    # Homem 184 cm, pescoço 42, abdômen 105 (forma em polegadas dá 26,4: as duas formas
    # publicadas diferem por arredondamento dos coeficientes)
    assert navy_body_fat("male", D("184"), D("42"), D("105")) == D("26.3")
    # Mulher 170 cm, pescoço 33, cintura 78, quadril 100
    assert navy_body_fat("female", D("170"), D("33"), D("78"), D("100")) == D("29.6")


def test_navy_validations():
    with pytest.raises(ValueError):
        navy_body_fat("female", D("170"), D("33"), D("78"))
    with pytest.raises(ValueError):
        navy_body_fat("male", D("184"), D("50"), D("45"))
