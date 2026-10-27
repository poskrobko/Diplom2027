from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas import ParseRequest, ParseResponse
from app.services.parse_profile import RefItem

router = APIRouter(tags=["profile"])


@router.post("/profile/parse", response_model=ParseResponse, summary="Свободный текст → черновик профиля")
async def parse_profile(body: ParseRequest, request: Request) -> dict:
    city = hotel = None
    if body.criteria:
        city = [RefItem(c.code, c.name or c.code) for c in body.criteria if c.level == "city"] or None
        hotel = [RefItem(c.code, c.name or c.code) for c in body.criteria if c.level == "hotel"] or None
    categories = [RefItem(c.code, c.name or c.code) for c in body.categories] if body.categories else None
    amenities = [RefItem(c.code, c.name or c.code) for c in body.amenities] if body.amenities else None
    outcome = await request.app.state.parse_service.parse(
        body.text, body.today, city, hotel, categories, amenities
    )
    return outcome.to_dict()
