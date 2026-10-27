"""Профили предпочтений (раздел 6 контракта 03). Доступ: tourist и старше, только свои профили."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.models import PreferenceProfile, User
from app.schemas.profiles import ParseResult, ParseTextRequest, ProfileInput, ProfileOut, ProfileShort
from app.security.deps import require_tourist
from app.services import profiles as service
from app.services.profile_parsing import parse_profile_text

router = APIRouter(prefix="/profiles", tags=["Профили предпочтений"], responses=errors(401, 403))


@router.get("", response_model=list[ProfileShort], summary="Мои профили")
async def list_profiles(
    user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> list[ProfileShort]:
    rows = (
        await session.scalars(
            select(PreferenceProfile).where(PreferenceProfile.user_id == user.id).order_by(PreferenceProfile.id)
        )
    ).all()
    return [
        ProfileShort(id=p.id, name=p.name, source=p.source, month=p.month, nights=p.nights, updated_at=p.updated_at)
        for p in rows
    ]


@router.post("", response_model=ProfileOut, status_code=201, responses=errors(409, 422), summary="Создать профиль")
async def create_profile(
    body: ProfileInput, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> ProfileOut:
    profile = await service.create_profile(session, user, body)
    return service.profile_to_out(profile, await service.load_reference_maps(session))


@router.post(
    "/parse-text",
    response_model=ParseResult,
    responses=errors(422, 503),
    summary="Черновик профиля из свободного текста",
)
async def parse_text(
    body: ParseTextRequest,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> ParseResult:
    return await parse_profile_text(session, ai, body.text, user.id)


@router.get("/{profile_id}", response_model=ProfileOut, responses=errors(404), summary="Профиль")
async def get_profile(
    profile_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> ProfileOut:
    profile = await service.get_user_profile(session, user, profile_id)
    return service.profile_to_out(profile, await service.load_reference_maps(session))


@router.put("/{profile_id}", response_model=ProfileOut, responses=errors(404, 422), summary="Изменить профиль")
async def update_profile(
    profile_id: int,
    body: ProfileInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> ProfileOut:
    profile = await service.update_profile(session, user, profile_id, body)
    return service.profile_to_out(profile, await service.load_reference_maps(session))


@router.delete("/{profile_id}", status_code=204, responses=errors(404), summary="Удалить профиль")
async def delete_profile(
    profile_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> Response:
    profile = await service.get_user_profile(session, user, profile_id)
    await session.delete(profile)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
