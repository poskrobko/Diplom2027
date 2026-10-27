from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas import (
    MatchGroupsRequest,
    MatchGroupsResponse,
    MatchItemIn,
    MatchItemsRequest,
    MatchItemsResponse,
)
from app.services.matching import MatchItem

router = APIRouter(tags=["matching"])


def _item(it: MatchItemIn) -> MatchItem:
    return MatchItem(id=it.id, vector=it.vector, text=it.text)


@router.post("/match/groups", response_model=MatchGroupsResponse, summary="Соответствие интересов городам")
async def match_groups(body: MatchGroupsRequest, request: Request) -> dict:
    groups = [(g.id, [_item(it) for it in g.items]) for g in body.groups]
    return await request.app.state.matching_service.match_groups(body.query, groups, body.top_k)


@router.post(
    "/match/items", response_model=MatchItemsResponse, summary="Соответствие интересов достопримечательностям"
)
async def match_items(body: MatchItemsRequest, request: Request) -> dict:
    return await request.app.state.matching_service.match_items(body.query, [_item(it) for it in body.items])
