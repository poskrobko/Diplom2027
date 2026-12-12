"""Импорт справочника из файла (контракт 08 §9): предпросмотр (dry_run) → commit.

Предпросмотр проверяет файл и считает, что будет создано / обновлено, ничего не меняя в справочнике;
провалидированные строки сохраняются в kb_import_jobs.payload, ошибки — в kb_import_errors.
При commit строки повторно сопоставляются с текущим состоянием справочника и применяются.
Строки с ошибками и строки без изменений учитываются как пропущенные (skipped).
"""

import csv
import io
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, not_found
from app.features.kb_import.entities import Lookups, RowError, apply_rows, validate_rows
from app.features.kb_import.parsing import ImportFileError, read_rows
from app.models import User
from app.models.diploma import KbImportError, KbImportJob

MAX_ERRORS = 1000
ENTITY_NAMES = {
    "cities": "Города",
    "hotels": "Отели",
    "attractions": "Достопримечательности",
    "climate": "Климат",
}


async def _errors(session: AsyncSession, job_id: int) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(KbImportError)
            .where(KbImportError.job_id == job_id)
            .order_by(KbImportError.row_no, KbImportError.field)
        )
    ).all()
    return [{"row": e.row_no, "field": e.field, "message": e.message} for e in rows]


async def job_view(session: AsyncSession, job: KbImportJob) -> dict[str, Any]:
    await session.refresh(job)
    return {
        "job_id": job.id,
        "entity": job.entity,
        "file_name": job.file_name,
        "status": job.status,
        "total": job.total,
        "created": job.created,
        "updated": job.updated,
        "skipped": job.skipped,
        "errors": await _errors(session, job.id),
        "created_at": job.created_at.isoformat(),
        "committed_at": job.committed_at.isoformat() if job.committed_at else None,
    }


def _store_errors(session: AsyncSession, job_id: int, errors: list[RowError]) -> None:
    seen: set[tuple[int, str]] = set()
    for e in errors:
        key = (e.row, e.field)
        if key in seen:
            continue
        seen.add(key)
        if len(seen) > MAX_ERRORS:
            break
        session.add(KbImportError(job_id=job_id, row_no=e.row, field=e.field, message=e.message))


async def run_import(
    session: AsyncSession, user: User, entity: str, file_name: str, content: bytes, dry_run: bool
) -> tuple[dict[str, Any], list[int]]:
    """Проверка файла и (если dry_run=False) немедленное применение. Возвращает задание и id
    достопримечательностей, чьи векторы нужно пересчитать."""
    job = KbImportJob(entity=entity, file_name=file_name[:255] or "без имени", status="failed", created_by=user.id)
    job.total = job.created = job.updated = job.skipped = 0
    try:
        rows = read_rows(file_name, content)
    except ImportFileError as exc:
        session.add(job)
        await session.flush()
        _store_errors(session, job.id, [RowError(0, "file", str(exc))])
        await session.commit()
        return await job_view(session, job), []

    lookups = await Lookups.load(session)
    validated = validate_rows(entity, rows, lookups)
    job.total = len(rows)
    job.payload = validated.rows
    session.add(job)
    await session.flush()
    _store_errors(session, job.id, validated.errors)
    attraction_ids: list[int] = []
    if validated.rows:
        report = await apply_rows(session, entity, validated.rows, lookups, write=not dry_run)
        job.created, job.updated = report.created, report.updated
        job.skipped = len({e.row for e in validated.errors}) + report.unchanged
        job.status = "validated" if dry_run else "imported"
        if not dry_run:
            job.committed_at = datetime.now(UTC)
            attraction_ids = report.attraction_ids
    else:
        job.skipped = len({e.row for e in validated.errors})
    await session.commit()
    return await job_view(session, job), attraction_ids


async def get_job(session: AsyncSession, job_id: int) -> KbImportJob:
    job = await session.get(KbImportJob, job_id)
    if job is None:
        raise not_found("Задание импорта не найдено")
    return job


async def commit_job(session: AsyncSession, job_id: int) -> tuple[dict[str, Any], list[int]]:
    job = await get_job(session, job_id)
    if job.status == "imported":
        raise AppError(409, "import_committed", "Этот импорт уже выполнен")
    if job.status != "validated" or not job.payload:
        raise AppError(400, "import_failed", "В файле нет корректных записей — исправьте ошибки и загрузите файл снова")
    lookups = await Lookups.load(session)
    rows = job.payload
    # Справочник мог измениться после предпросмотра: строки, ссылки которых пропали, пропускаются.
    valid = [
        r
        for r in rows
        if (r.get("city_id") is None or r["city_id"] in lookups.city_ids)
        and (r.get("country_id") is None or r["country_id"] in lookups.countries.values())
    ]
    report = await apply_rows(session, job.entity, valid, lookups, write=True)
    error_rows = len({e["row"] for e in await _errors(session, job.id)})
    job.created, job.updated = report.created, report.updated
    job.skipped = error_rows + report.unchanged + (len(rows) - len(valid))
    job.status = "imported"
    job.committed_at = datetime.now(UTC)
    await session.commit()
    return await job_view(session, job), report.attraction_ids


async def list_jobs(session: AsyncSession, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    total = await session.scalar(select(func.count()).select_from(KbImportJob)) or 0
    errors_count = select(KbImportError.job_id, func.count().label("n")).group_by(KbImportError.job_id).subquery()
    rows = (
        await session.execute(
            select(KbImportJob, User.email, errors_count.c.n)
            .outerjoin(User, User.id == KbImportJob.created_by)
            .outerjoin(errors_count, errors_count.c.job_id == KbImportJob.id)
            .order_by(KbImportJob.created_at.desc(), KbImportJob.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        {
            "job_id": job.id,
            "entity": job.entity,
            "entity_name": ENTITY_NAMES[job.entity],
            "file_name": job.file_name,
            "status": job.status,
            "total": job.total,
            "created": job.created,
            "updated": job.updated,
            "skipped": job.skipped,
            "errors_count": n or 0,
            "created_by_email": email,
            "created_at": job.created_at.isoformat(),
            "committed_at": job.committed_at.isoformat() if job.committed_at else None,
        }
        for job, email, n in rows
    ]
    return items, total


# --- шаблоны ---

TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "cities": [
        {
            "country_iso": "TR",
            "name": "Анталья",
            "latitude": 36.8969,
            "longitude": 30.7133,
            "description": "Курорт на Средиземном море: пляжи, старый город Калеичи, античные руины и водопады.",
            "avg_daily_cost_byn": 134,
            "flight_price_byn": 1252,
            "flight_hours": 3.5,
            "scores": {
                "beach": 9,
                "culture": 6,
                "nature": 7,
                "gastronomy": 7,
                "nightlife": 6,
                "safety": 7,
                "family_friendly": 9,
            },
        }
    ],
    "climate": [
        {
            "country_iso": "TR",
            "city": "Анталья",
            "month": 7,
            "avg_temp_c": 28.5,
            "precipitation_mm": 5,
            "sea_temp_c": 27,
        }
    ],
    "hotels": [
        {
            "country_iso": "TR",
            "city": "Анталья",
            "name": "Отель «Пример»",
            "stars": 4,
            "rating": 8.6,
            "price_per_night_byn": 283,
            "distance_center_km": 2.5,
            "latitude": 36.8841,
            "longitude": 30.7056,
            "description": "Отель у моря с бассейном и завтраком.",
            "amenities": ["wifi", "breakfast", "pool"],
        }
    ],
    "attractions": [
        {
            "country_iso": "TR",
            "city": "Анталья",
            "name": "Археологический музей Антальи",
            "category": "museum",
            "description": "Один из крупнейших музеев Турции: находки из античных городов региона.",
            "latitude": 36.8853,
            "longitude": 30.6800,
            "visit_duration_min": 120,
            "price_byn": 45,
            "popularity": 8,
            "opening_hours": "Tu-Su 09:00-19:00",
        }
    ],
}
SCORE_COLUMNS = ("beach", "culture", "nature", "gastronomy", "nightlife", "safety", "family_friendly")


def template(entity: str, fmt: str) -> tuple[bytes, str, str]:
    """Содержимое, тип и имя файла шаблона."""
    rows = TEMPLATES[entity]
    if fmt == "json":
        body = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
        return body.encode("utf-8"), "application/json; charset=utf-8", f"template_{entity}.json"
    flat = []
    for row in rows:
        item = {k: v for k, v in row.items() if k != "scores"}
        if "scores" in row:
            item.update({f"score_{k}": row["scores"].get(k) for k in SCORE_COLUMNS})
        if isinstance(item.get("amenities"), list):
            item["amenities"] = "|".join(item["amenities"])
        flat.append(item)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(flat[0]), delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for item in flat:
        writer.writerow(
            {k: ("" if v is None else str(v).replace(".", ",") if isinstance(v, float) else v) for k, v in item.items()}
        )
    # BOM — чтобы Excel открыл UTF-8 корректно.
    return ("﻿" + buffer.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", f"template_{entity}.csv"
