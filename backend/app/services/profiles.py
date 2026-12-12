"""Сохранение и чтение профилей предпочтений; снимок профиля для журнала запусков."""

import base64
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.errors import AppError, not_found, validation_failed
from app.features import hooks
from app.features.flags import is_enabled
from app.models import (
    Amenity,
    AttractionCategory,
    Country,
    Criterion,
    PreferenceProfile,
    ProfileAmenity,
    ProfileExcludedCountry,
    ProfileInterestCategory,
    ProfileWeight,
    User,
)
from app.schemas.profiles import ProfileInput, ProfileOut
from app.security.crypto import decrypt_optional, decrypt_str, encrypt_optional, encrypt_str


@dataclass
class ReferenceMaps:
    """Соответствие кодов справочников и их id в БД."""

    criteria: dict[str, Criterion]
    categories: dict[str, AttractionCategory]
    amenities: dict[str, Amenity]

    def criterion_by_id(self) -> dict[int, Criterion]:
        return {c.id: c for c in self.criteria.values()}


async def load_reference_maps(session: AsyncSession) -> ReferenceMaps:
    criteria = {c.code: c for c in (await session.scalars(select(Criterion))).all()}
    categories = {c.code: c for c in (await session.scalars(select(AttractionCategory))).all()}
    amenities = {a.code: a for a in (await session.scalars(select(Amenity))).all()}
    return ReferenceMaps(criteria, categories, amenities)


def _profile_options():
    return (
        selectinload(PreferenceProfile.weights),
        selectinload(PreferenceProfile.interest_categories),
        selectinload(PreferenceProfile.amenities),
        selectinload(PreferenceProfile.excluded_countries),
    )


async def get_user_profile(session: AsyncSession, user: User, profile_id: int) -> PreferenceProfile:
    profile = await session.scalar(
        select(PreferenceProfile)
        .where(PreferenceProfile.id == profile_id, PreferenceProfile.user_id == user.id)
        .options(*_profile_options())
    )
    if profile is None:
        raise not_found("Профиль не найден")
    return profile


def profile_to_input(profile: PreferenceProfile, maps: ReferenceMaps) -> ProfileInput:
    by_id = maps.criterion_by_id()
    city_w: dict[str, int] = {}
    hotel_w: dict[str, int] = {}
    for w in profile.weights:
        criterion = by_id[w.criterion_id]
        (city_w if criterion.level == "city" else hotel_w)[criterion.code] = w.weight
    cat_by_id = {c.id: c.code for c in maps.categories.values()}
    am_by_id = {a.id: a.code for a in maps.amenities.values()}
    return ProfileInput.model_validate(
        {
            "name": profile.name,
            "source": profile.source,
            "constraints": {
                "month": profile.month,
                "nights": profile.nights,
                "adults": profile.adults,
                "children": profile.children,
                "budget_byn": None if profile.budget_byn is None else float(profile.budget_byn),
                "visa_free_only": profile.visa_free_only,
                "max_flight_hours": None if profile.max_flight_hours is None else float(profile.max_flight_hours),
                "preferred_climate": profile.preferred_climate,
                "excluded_country_ids": sorted(e.country_id for e in profile.excluded_countries),
            },
            "weights": city_w,
            "interests_text": decrypt_optional(profile.interests_text_enc),
            "interest_categories": sorted(cat_by_id[c.category_id] for c in profile.interest_categories),
            "hotel": {
                "weights": hotel_w,
                "min_stars": profile.min_stars,
                "amenities": sorted(am_by_id[a.amenity_id] for a in profile.amenities),
            },
        }
    )


def profile_to_out(profile: PreferenceProfile, maps: ReferenceMaps) -> ProfileOut:
    data = profile_to_input(profile, maps)
    return ProfileOut(**data.model_dump(), id=profile.id, created_at=profile.created_at, updated_at=profile.updated_at)


async def _check_countries(session: AsyncSession, ids: list[int]) -> None:
    if not ids:
        return
    found = set((await session.scalars(select(Country.id).where(Country.id.in_(ids)))).all())
    missing = [i for i in ids if i not in found]
    if missing:
        raise validation_failed(
            {"constraints.excluded_country_ids": f"Неизвестные страны: {', '.join(map(str, missing))}"}
        )


def _apply(profile: PreferenceProfile, data: ProfileInput, maps: ReferenceMaps) -> None:
    c = data.constraints
    profile.name = data.name
    profile.source = data.source
    profile.month = c.month
    profile.nights = c.nights
    profile.adults = c.adults
    profile.children = c.children
    profile.budget_byn = c.budget_byn  # type: ignore[assignment]
    profile.visa_free_only = c.visa_free_only
    profile.max_flight_hours = c.max_flight_hours  # type: ignore[assignment]
    profile.preferred_climate = c.preferred_climate
    profile.interests_text_enc = encrypt_optional(data.interests_text)
    profile.min_stars = data.hotel.min_stars

    weights = {**data.city_weights(), **data.hotel_weights()}
    profile.weights = [
        ProfileWeight(criterion_id=maps.criteria[code].id, weight=value)
        for code, value in weights.items()
        if code in maps.criteria
    ]
    profile.interest_categories = [
        ProfileInterestCategory(category_id=maps.categories[code].id) for code in data.interest_categories
    ]
    profile.amenities = [ProfileAmenity(amenity_id=maps.amenities[code].id) for code in data.hotel.amenities]
    profile.excluded_countries = [
        ProfileExcludedCountry(country_id=cid) for cid in data.constraints.excluded_country_ids
    ]


async def create_profile(
    session: AsyncSession, user: User, data: ProfileInput, reason: str = "create"
) -> PreferenceProfile:
    if not is_enabled("multi_profiles"):
        count = await session.scalar(
            select(func.count()).select_from(PreferenceProfile).where(PreferenceProfile.user_id == user.id)
        )
        if count:
            raise AppError(409, "profile_limit", "В этой версии доступен один профиль")
    else:
        await hooks.check_profile_limit(session, user)  # диплом: не более 5 профилей
    await _check_countries(session, data.constraints.excluded_country_ids)
    maps = await load_reference_maps(session)
    profile = PreferenceProfile(user_id=user.id)
    profile.weights = []
    _apply(profile, data, maps)
    session.add(profile)
    await hooks.profile_saved(session, profile, data, reason)  # диплом: версия профиля
    await session.commit()
    return await get_user_profile(session, user, profile.id)


async def update_profile(
    session: AsyncSession, user: User, profile_id: int, data: ProfileInput, reason: str = "edit"
) -> PreferenceProfile:
    profile = await get_user_profile(session, user, profile_id)
    await _check_countries(session, data.constraints.excluded_country_ids)
    maps = await load_reference_maps(session)
    # Связующие строки пересоздаются: сначала удаляем старые, чтобы не нарушить составные PK.
    profile.weights, profile.interest_categories, profile.amenities, profile.excluded_countries = [], [], [], []
    await session.flush()
    _apply(profile, data, maps)
    await hooks.profile_saved(session, profile, data, reason)
    await session.commit()
    session.expire(profile)
    return await get_user_profile(session, user, profile_id)


# --- снимок профиля для recommendation_runs.profile_snapshot ---


def make_snapshot(profile_id: int, data: ProfileInput) -> dict[str, Any]:
    """Снимок профиля; текст интересов хранится зашифрованным (поле interests_text_enc, base64)."""
    snapshot = data.model_dump(mode="json")
    text = snapshot.pop("interests_text", "")
    snapshot["interests_text_enc"] = base64.b64encode(encrypt_str(text)).decode("ascii") if text else None
    snapshot["id"] = profile_id
    return snapshot


def snapshot_to_input(snapshot: dict[str, Any]) -> ProfileInput:
    data = {k: v for k, v in snapshot.items() if k not in {"id", "interests_text_enc"}}
    enc = snapshot.get("interests_text_enc")
    data["interests_text"] = decrypt_str(base64.b64decode(enc)) if enc else ""
    return ProfileInput.model_validate(data)


def snapshot_public(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Снимок для ответа клиенту (с расшифрованным текстом интересов)."""
    return {"id": snapshot.get("id"), **snapshot_to_input(snapshot).model_dump(mode="json")}
