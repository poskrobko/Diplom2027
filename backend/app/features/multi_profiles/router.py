"""История версий и дублирование профилей."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.features.multi_profiles import service
from app.models import User
from app.schemas.profiles import ProfileOut
from app.security.deps import require_tourist
from app.services.profiles import load_reference_maps, profile_to_out

router = APIRouter(prefix="/profiles", tags=["Профили: версии"], responses=errors(401, 403))


class VersionShort(BaseModel):
    version_no: int
    reason: Literal["create", "edit", "learning", "restore"]
    created_at: datetime
    summary: str


class VersionOut(VersionShort):
    profile: dict[str, Any]


@router.get("/{profile_id}/versions", response_model=list[VersionShort], responses=errors(404), summary="История")
async def versions(
    profile_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> list[dict[str, Any]]:
    return await service.list_versions(session, user, profile_id)


@router.get(
    "/{profile_id}/versions/{version_no}", response_model=VersionOut, responses=errors(404), summary="Версия профиля"
)
async def version(
    profile_id: int,
    version_no: int,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    return await service.get_version(session, user, profile_id, version_no)


@router.post(
    "/{profile_id}/versions/{version_no}/restore",
    response_model=ProfileOut,
    responses=errors(404),
    summary="Восстановить версию",
)
async def restore(
    profile_id: int,
    version_no: int,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> ProfileOut:
    profile = await service.restore_version(session, user, profile_id, version_no)
    return profile_to_out(profile, await load_reference_maps(session))


@router.post(
    "/{profile_id}/duplicate",
    response_model=ProfileOut,
    status_code=201,
    responses=errors(404, 409),
    summary="Дублировать профиль",
)
async def duplicate(
    profile_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> ProfileOut:
    profile = await service.duplicate_profile(session, user, profile_id)
    return profile_to_out(profile, await load_reference_maps(session))
