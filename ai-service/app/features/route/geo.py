"""Расстояния и время переходов между объектами."""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088  # средний радиус Земли (IUGG)
STREET_FACTOR = 1.3  # поправка «по прямой → по улицам»


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние по дуге большого круга, км."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def travel_minutes(lat1: float, lon1: float, lat2: float, lon2: float, speed_kmh: float) -> int:
    """Время перехода, целые минуты с округлением вверх: гаверсинус × 1.3 / скорость."""
    km = haversine_km(lat1, lon1, lat2, lon2) * STREET_FACTOR
    minutes = km / speed_kmh * 60.0
    return max(0, math.ceil(minutes - 1e-9))
