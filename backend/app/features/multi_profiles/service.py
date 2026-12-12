"""Несколько профилей и история изменений (контракт 08 §7).

Каждое изменение профиля (создание, правка, применение предложения, восстановление) — запись
profile_versions со снимком ProfileInput; текст интересов в снимке зашифрован, как в запусках подбора.
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, not_found
from app.features.flags import is_enabled
from app.models import Country, Criterion, PreferenceProfile, User
from app.models.diploma import ProfileVersion
from app.schemas.profiles import ProfileInput
from app.services.formatting import MONTHS_NOMINATIVE, fmt_money, fmt_number
from app.services.profiles import (
    create_profile,
    get_user_profile,
    load_reference_maps,
    make_snapshot,
    profile_to_input,
    snapshot_to_input,
    update_profile,
)

PROFILE_LIMIT = 5
REASON_LABELS = {
    "create": "Создание",
    "edit": "Изменение",
    "learning": "Корректировка по оценке подборки",
    "restore": "Восстановление версии",
}
SUMMARY_ITEMS = 5


async def check_limit(session: AsyncSession, user: User) -> None:
    count = await session.scalar(
        select(func.count()).select_from(PreferenceProfile).where(PreferenceProfile.user_id == user.id)
    )
    if (count or 0) >= PROFILE_LIMIT:
        raise AppError(409, "profile_limit", f"Можно создать не более {PROFILE_LIMIT} профилей")


async def add_version(session: AsyncSession, profile_id: int, data: ProfileInput, reason: str) -> ProfileVersion:
    last = await session.scalar(
        select(func.max(ProfileVersion.version_no)).where(ProfileVersion.profile_id == profile_id)
    )
    snapshot = make_snapshot(profile_id, data)
    snapshot.pop("id", None)
    version = ProfileVersion(profile_id=profile_id, version_no=(last or 0) + 1, reason=reason, snapshot=snapshot)
    session.add(version)
    return version


def _snapshot_input(snapshot: dict[str, Any]) -> ProfileInput:
    return snapshot_to_input(snapshot)


def _fmt(key: str, value: Any) -> str:
    if value is None:
        return "не задано"
    if isinstance(value, bool):
        return "да" if value else "нет"
    if key == "month":
        return MONTHS_NOMINATIVE[int(value) - 1]
    if key == "budget_byn":
        return fmt_money(value)
    if isinstance(value, float):
        return fmt_number(value)
    return str(value)


CONSTRAINT_LABELS = {
    "month": "месяц",
    "nights": "ночей",
    "adults": "взрослых",
    "children": "детей",
    "budget_byn": "бюджет",
    "visa_free_only": "только без визы",
    "max_flight_hours": "макс. перелёт, ч",
    "preferred_climate": "климат",
}


def summarize(current: ProfileInput, previous: ProfileInput | None, reason: str, names: dict[str, str]) -> str:
    """Краткое описание версии на русском: что изменилось относительно предыдущей."""
    label = REASON_LABELS[reason]
    if previous is None:
        c = current.constraints
        return (
            f"{label}: «{current.name}», {MONTHS_NOMINATIVE[c.month - 1]}, {c.nights} ноч., "
            f"{c.adults} взр. + {c.children} дет."
        )
    changes: list[str] = []
    if current.name != previous.name:
        changes.append(f"название «{previous.name}» → «{current.name}»")
    a, b = previous.constraints.model_dump(), current.constraints.model_dump()
    for key, title in CONSTRAINT_LABELS.items():
        if a.get(key) != b.get(key):
            changes.append(f"{title}: {_fmt(key, a.get(key))} → {_fmt(key, b.get(key))}")
    if a.get("excluded_country_ids") != b.get("excluded_country_ids"):
        changes.append("исключённые страны")
    for kind, before, after in (
        ("city", previous.city_weights(), current.city_weights()),
        ("hotel", previous.hotel_weights(), current.hotel_weights()),
    ):
        for code in after:
            if before.get(code) != after[code]:
                prefix = "" if kind == "city" else "отель: "
                changes.append(f"{prefix}{names.get(code, code)} {before.get(code)} → {after[code]}")
    if current.interests_text != previous.interests_text:
        changes.append("текст интересов")
    if current.interest_categories != previous.interest_categories:
        changes.append("категории интересов")
    if current.hotel.min_stars != previous.hotel.min_stars or current.hotel.amenities != previous.hotel.amenities:
        changes.append("требования к отелю")
    if not changes:
        return f"{label}: без изменений"
    extra = len(changes) - SUMMARY_ITEMS
    text = "; ".join(changes[:SUMMARY_ITEMS])
    return f"{label}: {text}" + (f" и ещё {extra}" if extra > 0 else "")


async def _versions(session: AsyncSession, profile_id: int) -> list[ProfileVersion]:
    return list(
        (
            await session.scalars(
                select(ProfileVersion)
                .where(ProfileVersion.profile_id == profile_id)
                .order_by(ProfileVersion.version_no)
            )
        ).all()
    )


async def _names(session: AsyncSession) -> dict[str, str]:
    return {c.code: c.name for c in (await session.scalars(select(Criterion))).all()}


def _short(v: ProfileVersion, summary: str) -> dict[str, Any]:
    return {"version_no": v.version_no, "reason": v.reason, "created_at": v.created_at.isoformat(), "summary": summary}


async def list_versions(session: AsyncSession, user: User, profile_id: int) -> list[dict[str, Any]]:
    await get_user_profile(session, user, profile_id)
    versions = await _versions(session, profile_id)
    names = await _names(session)
    out = []
    previous: ProfileInput | None = None
    for v in versions:
        current = _snapshot_input(v.snapshot)
        out.append(_short(v, summarize(current, previous, v.reason, names)))
        previous = current
    return list(reversed(out))  # новые — сверху


async def get_version(session: AsyncSession, user: User, profile_id: int, version_no: int) -> dict[str, Any]:
    await get_user_profile(session, user, profile_id)
    versions = await _versions(session, profile_id)
    index = next((i for i, v in enumerate(versions) if v.version_no == version_no), None)
    if index is None:
        raise not_found("Версия профиля не найдена")
    v = versions[index]
    current = _snapshot_input(v.snapshot)
    previous = _snapshot_input(versions[index - 1].snapshot) if index > 0 else None
    return {
        **_short(v, summarize(current, previous, v.reason, await _names(session))),
        "profile": current.model_dump(mode="json"),
    }


async def restore_version(session: AsyncSession, user: User, profile_id: int, version_no: int) -> PreferenceProfile:
    await get_user_profile(session, user, profile_id)
    version = await session.scalar(
        select(ProfileVersion).where(ProfileVersion.profile_id == profile_id, ProfileVersion.version_no == version_no)
    )
    if version is None:
        raise not_found("Версия профиля не найдена")
    data = _snapshot_input(version.snapshot)
    # Страны справочника не удаляются (только архив), но на всякий случай отбрасываем исчезнувшие.
    ids = data.constraints.excluded_country_ids
    if ids:
        existing = set((await session.scalars(select(Country.id).where(Country.id.in_(ids)))).all())
        data.constraints.excluded_country_ids = [i for i in ids if i in existing]
    return await update_profile(session, user, profile_id, data, reason="restore")


async def duplicate_profile(session: AsyncSession, user: User, profile_id: int) -> PreferenceProfile:
    source = await get_user_profile(session, user, profile_id)
    data = profile_to_input(source, await load_reference_maps(session))
    suffix = " (копия)"
    data.name = data.name[: 100 - len(suffix)] + suffix
    copy = await create_profile(session, user, data)
    if is_enabled("ahp"):
        from app.features.ahp.service import copy_ahp

        await copy_ahp(session, profile_id, copy.id)
        await session.commit()
    return copy
