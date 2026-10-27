"""Администрирование (раздел 9 контракта 03). Доступ: только admin."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.config import get_settings
from app.db import get_session
from app.errors import AppError, not_found
from app.features.flags import feature_flags
from app.models import AICallLog, Backup, Criterion, User
from app.schemas.admin import (
    AILogEntry,
    AILogStats,
    BackupOut,
    CriterionPatch,
    OperationStats,
    SystemInfo,
    UserPatch,
)
from app.schemas.auth import Role, UserOut
from app.schemas.catalog import CriterionAdminOut
from app.schemas.common import Page
from app.security.deps import require_admin
from app.services.auth import revoke_all, user_out
from app.services.backup import create_backup, list_backups
from app.services.catalog import escape_like

router = APIRouter(
    prefix="/admin", tags=["Администрирование"], dependencies=[Depends(require_admin)], responses=errors(401, 403)
)


# --- пользователи ---


@router.get("/users", response_model=Page[UserOut], summary="Пользователи")
async def users(
    search: str | None = Query(None, max_length=100, description="Поиск по email"),
    role: Role | None = Query(None),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[UserOut]:
    # Имя хранится зашифрованным, поэтому поиск — только по email.
    stmt = select(User)
    if search:
        stmt = stmt.where(User.email.ilike(f"%{escape_like(search.strip().lower())}%", escape="\\"))
    if role:
        stmt = stmt.where(User.role == role)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (await session.scalars(stmt.order_by(User.id).offset(pg.offset).limit(pg.page_size))).all()
    return Page(items=[user_out(u) for u in rows], total=total, page=pg.page, page_size=pg.page_size)


@router.patch("/users/{user_id}", response_model=UserOut, responses=errors(400, 404), summary="Роль и блокировка")
async def patch_user(
    user_id: int, body: UserPatch, admin: User = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> UserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise not_found("Пользователь не найден")
    if user.id == admin.id and (body.is_active is False or (body.role is not None and body.role != "admin")):
        raise AppError(400, "self_modification", "Нельзя снять с себя роль администратора или заблокировать себя")
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
        if not body.is_active:
            await revoke_all(session, user.id)  # заблокированный теряет все сеансы
    await session.commit()
    await session.refresh(user)
    return user_out(user)


# --- критерии ---


@router.get("/criteria", response_model=list[CriterionAdminOut], summary="Все критерии")
async def criteria(session: AsyncSession = Depends(get_session)) -> list[Criterion]:
    return list((await session.scalars(select(Criterion).order_by(Criterion.sort_order))).all())


@router.patch("/criteria/{code}", response_model=CriterionAdminOut, responses=errors(404), summary="Изменить критерий")
async def patch_criterion(code: str, body: CriterionPatch, session: AsyncSession = Depends(get_session)) -> Criterion:
    criterion = await session.scalar(select(Criterion).where(Criterion.code == code))
    if criterion is None:
        raise not_found("Критерий не найден")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(criterion, key, value.strip() if isinstance(value, str) else value)
    await session.commit()
    await session.refresh(criterion)
    return criterion


# --- журнал ИИ ---


@router.get("/ai-log", response_model=Page[AILogEntry], summary="Журнал вызовов ИИ-сервиса")
async def ai_log(
    operation: str | None = Query(None),
    status: str | None = Query(None),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[AILogEntry]:
    stmt = select(AICallLog, User.email).outerjoin(User, User.id == AICallLog.user_id)
    if operation:
        stmt = stmt.where(AICallLog.operation == operation)
    if status:
        stmt = stmt.where(AICallLog.status == status)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await session.execute(
            stmt.order_by(AICallLog.created_at.desc(), AICallLog.id.desc()).offset(pg.offset).limit(pg.page_size)
        )
    ).all()
    items = [
        AILogEntry(
            id=e.id,
            created_at=e.created_at,
            user_email=email,
            operation=e.operation,
            provider=e.provider,
            model=e.model,
            status=e.status,
            cached=e.cached,
            latency_ms=e.latency_ms,
            error_text=e.error_text,
        )
        for e, email in rows
    ]
    return Page(items=items, total=total, page=pg.page, page_size=pg.page_size)


@router.get("/ai-log/stats", response_model=AILogStats, summary="Статистика вызовов ИИ за 7 дней")
async def ai_log_stats(session: AsyncSession = Depends(get_session)) -> AILogStats:
    since = datetime.now(UTC) - timedelta(days=7)
    rows = (
        await session.execute(
            select(AICallLog.operation, AICallLog.status, func.count(), func.avg(AICallLog.latency_ms))
            .where(AICallLog.created_at >= since)
            .group_by(AICallLog.operation, AICallLog.status)
        )
    ).all()
    by_op: dict[str, dict] = {}
    totals = {"ok": 0, "fallback": 0, "error": 0}
    latency_sum = 0.0
    for operation, status, count, avg in rows:
        bucket = by_op.setdefault(operation, {"ok": 0, "fallback": 0, "error": 0, "lat": 0.0})
        bucket[status] += count
        bucket["lat"] += float(avg or 0) * count
        totals[status] += count
        latency_sum += float(avg or 0) * count
    total = sum(totals.values())

    def avg_of(lat: float, n: int) -> float | None:
        return round(lat / n, 1) if n else None

    return AILogStats(
        total=total,
        **totals,
        avg_latency_ms=avg_of(latency_sum, total),
        by_operation={
            op: OperationStats(
                total=b["ok"] + b["fallback"] + b["error"],
                ok=b["ok"],
                fallback=b["fallback"],
                error=b["error"],
                avg_latency_ms=avg_of(b["lat"], b["ok"] + b["fallback"] + b["error"]),
            )
            for op, b in sorted(by_op.items())
        },
    )


# --- резервные копии ---


def _backup_out(backup: Backup, email: str | None) -> BackupOut:
    return BackupOut(
        id=backup.id,
        file_name=backup.file_name,
        size_bytes=backup.size_bytes,
        status=backup.status,
        created_at=backup.created_at,
        created_by_email=email,
        error_text=backup.error_text,
    )


@router.get("/backups", response_model=list[BackupOut], summary="Резервные копии")
async def backups(session: AsyncSession = Depends(get_session)) -> list[BackupOut]:
    records = await list_backups(session)
    ids = {b.created_by for b in records if b.created_by}
    emails = dict((await session.execute(select(User.id, User.email).where(User.id.in_(ids)))).all()) if ids else {}
    return [_backup_out(b, emails.get(b.created_by)) for b in records]


@router.post(
    "/backups", response_model=BackupOut, status_code=201, responses=errors(500), summary="Создать резервную копию"
)
async def make_backup(admin: User = Depends(require_admin), session: AsyncSession = Depends(get_session)) -> BackupOut:
    record = await create_backup(session, admin.id)
    if record.status != "ok":
        raise AppError(500, "backup_failed", f"Не удалось создать резервную копию: {record.error_text}")
    await session.refresh(record)
    return _backup_out(record, admin.email)


# --- состояние системы ---


@router.get("/system", response_model=SystemInfo, summary="Состояние системы")
async def system(session: AsyncSession = Depends(get_session), ai: AIClient = Depends(get_ai_client)) -> SystemInfo:
    try:
        version = await session.scalar(text("SHOW server_version"))
        size = await session.scalar(text("SELECT pg_database_size(current_database())"))
        name = await session.scalar(text("SELECT current_database()"))
        revision = await session.scalar(text("SELECT string_agg(version_num, ',') FROM alembic_version"))
        db = {"status": "ok", "database": name, "version": version, "size_bytes": size, "migrations": revision}
    except Exception:
        db = {"status": "error"}
    health = await ai.health()
    if health is None:
        ai_info = {"status": "unavailable", "llm": None, "embeddings": None}
    else:
        ai_info = {
            "status": health.get("status", "ok"),
            "llm": health.get("llm"),
            "embeddings": health.get("embeddings"),
            "methods": health.get("methods"),
        }
    settings = get_settings()
    return SystemInfo(edition=settings.edition, features=feature_flags(), db=db, ai_service=ai_info)
