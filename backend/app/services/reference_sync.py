"""Идемпотентная загрузка справочников критериев, категорий и удобств из shared/*.json."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Amenity, AttractionCategory, Criterion
from app.shared_data import criteria_defs, reference


@dataclass
class SyncReport:
    criteria_added: int = 0
    categories_added: int = 0
    amenities_added: int = 0


async def sync_reference(session: AsyncSession) -> SyncReport:
    """Добавляет недостающие записи; у существующих критериев обновляет только «структурные» поля
    (уровень, направление, источник, порядок) — название, описание и активность правит администратор."""
    report = SyncReport()

    existing = {c.code: c for c in (await session.scalars(select(Criterion))).all()}
    for item in criteria_defs():
        current = existing.get(item.code)
        if current is None:
            session.add(
                Criterion(
                    code=item.code,
                    name=item.name,
                    description=item.description,
                    level=item.level,
                    direction=item.direction,
                    value_source=item.value_source,
                    sort_order=item.sort_order,
                )
            )
            report.criteria_added += 1
        else:
            current.level = item.level
            current.direction = item.direction
            current.value_source = item.value_source
            current.sort_order = item.sort_order

    ref = reference()
    categories = {c.code: c for c in (await session.scalars(select(AttractionCategory))).all()}
    for item in ref["attraction_categories"]:
        if item["code"] in categories:
            categories[item["code"]].name = item["name"]
        else:
            session.add(AttractionCategory(code=item["code"], name=item["name"]))
            report.categories_added += 1

    amenities = {a.code: a for a in (await session.scalars(select(Amenity))).all()}
    for item in ref["amenities"]:
        if item["code"] in amenities:
            amenities[item["code"]].name = item["name"]
        else:
            session.add(Amenity(code=item["code"], name=item["name"]))
            report.amenities_added += 1

    await session.commit()
    return report
