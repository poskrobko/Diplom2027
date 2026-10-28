"""GET /api/kb/osm/search — поиск объекта в OpenStreetMap (эксперт)."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.features.osm_lookup.client import OSMClient
from app.features.osm_lookup.service import get_osm_client, search
from app.security.deps import require_expert

router = APIRouter(
    prefix="/kb/osm",
    tags=["База знаний: OpenStreetMap"],
    dependencies=[Depends(require_expert)],
    responses=errors(401, 403),
)


class OsmCandidate(BaseModel):
    name: str
    display_name: str
    lat: float
    lon: float
    osm_type: str | None
    osm_id: int | None
    category: str | None
    osm_tag: str | None
    opening_hours: str | None
    website: str | None


@router.get("/search", response_model=list[OsmCandidate], responses=errors(404, 422, 503), summary="Поиск в OSM")
async def osm_search(
    q: str = Query(..., min_length=2, max_length=200, description="Название объекта"),
    city_id: int | None = Query(None, description="Город — для уточнения поиска"),
    session: AsyncSession = Depends(get_session),
    client: OSMClient = Depends(get_osm_client),
) -> list[dict]:
    return await search(session, client, q, city_id)
