"""Поиск кандидатов в OpenStreetMap для форм достопримечательности, отеля и города."""

from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, not_found
from app.features.osm_lookup.client import LIMIT, OSMClient, OSMUnavailable
from app.models import City

VIEWBOX_DEG = 0.3  # окно поиска вокруг центра города (≈ 30 км)

# Теги OSM → категории достопримечательностей справочника (подсказка для формы).
CATEGORY_MAP: dict[tuple[str, str | None], str] = {
    ("tourism", "museum"): "museum",
    ("tourism", "gallery"): "museum",
    ("tourism", "artwork"): "history",
    ("historic", None): "history",
    ("amenity", "place_of_worship"): "religion",
    ("building", "church"): "religion",
    ("building", "cathedral"): "religion",
    ("building", "mosque"): "religion",
    ("leisure", "park"): "nature",
    ("leisure", "garden"): "nature",
    ("natural", "beach"): "beach",
    ("natural", None): "nature",
    ("leisure", "beach_resort"): "beach",
    ("tourism", "viewpoint"): "viewpoint",
    ("tourism", "theme_park"): "entertainment",
    ("tourism", "zoo"): "family",
    ("tourism", "aquarium"): "family",
    ("leisure", "water_park"): "family",
    ("amenity", "marketplace"): "food",
    ("amenity", "restaurant"): "food",
    ("amenity", "nightclub"): "nightlife",
    ("amenity", "bar"): "nightlife",
    ("shop", None): "shopping",
    ("leisure", "sports_centre"): "active",
}


def get_osm_client(request: Request) -> OSMClient:
    """Зависимость FastAPI (в тестах подменяется); клиент создаётся один раз на приложение."""
    client = getattr(request.app.state, "osm_client", None)
    if client is None:
        client = OSMClient()
        request.app.state.osm_client = client
    return client


def guess_category(osm_class: str | None, osm_type: str | None) -> str | None:
    if not osm_class:
        return None
    return CATEGORY_MAP.get((osm_class, osm_type)) or CATEGORY_MAP.get((osm_class, None))


def candidate(item: dict[str, Any]) -> dict[str, Any]:
    extratags = item.get("extratags") or {}
    osm_class = item.get("category") or item.get("class")
    osm_type = item.get("type")
    display = str(item.get("display_name") or "")
    return {
        "name": item.get("name") or display.split(",")[0].strip(),
        "display_name": display,
        "lat": float(item["lat"]),
        "lon": float(item["lon"]),
        "osm_type": item.get("osm_type"),
        "osm_id": item.get("osm_id"),
        "category": guess_category(osm_class, osm_type),
        "osm_tag": f"{osm_class}={osm_type}" if osm_class and osm_type else None,
        "opening_hours": extratags.get("opening_hours"),
        "website": extratags.get("website") or extratags.get("contact:website"),
    }


async def search(session: AsyncSession, client: OSMClient, query: str, city_id: int | None) -> list[dict[str, Any]]:
    viewbox = None
    text = query.strip()
    if city_id is not None:
        city = await session.get(City, city_id)
        if city is None:
            raise not_found("Город не найден")
        lat, lon = float(city.latitude), float(city.longitude)
        viewbox = (lon - VIEWBOX_DEG, lat + VIEWBOX_DEG, lon + VIEWBOX_DEG, lat - VIEWBOX_DEG)
        if city.name.lower() not in text.lower():
            text = f"{text}, {city.name}"
    try:
        items = await client.search(text, viewbox)
    except OSMUnavailable as exc:
        raise AppError(503, "osm_unavailable", "Нет доступа к OpenStreetMap") from exc
    out = []
    for item in items:
        try:
            out.append(candidate(item))
        except (KeyError, TypeError, ValueError):
            continue
    return out[:LIMIT]
