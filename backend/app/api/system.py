"""Конфигурация и состояние (раздел 1 контракта 03)."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.config import get_settings
from app.db import get_session
from app.features.flags import feature_flags
from app.features.registry import enabled_methods

router = APIRouter(tags=["Система"])


class ConfigOut(BaseModel):
    edition: str
    features: dict[str, bool]
    methods: list[str]


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    db: Literal["ok", "error"]
    ai_service: Literal["ok", "unavailable"]


@router.get("/config", response_model=ConfigOut, summary="Редакция и включённые функции")
async def get_config() -> ConfigOut:
    return ConfigOut(
        edition=get_settings().edition, features=feature_flags(), methods=[m.code for m in enabled_methods()]
    )


async def db_alive(session: AsyncSession) -> bool:
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@router.get("/health", response_model=HealthOut, summary="Состояние сервера, БД и ИИ-сервиса")
async def health(session: AsyncSession = Depends(get_session), ai: AIClient = Depends(get_ai_client)) -> HealthOut:
    db_ok = await db_alive(session)
    ai_ok = (await ai.health()) is not None
    return HealthOut(
        status="ok" if db_ok else "degraded", db="ok" if db_ok else "error", ai_service="ok" if ai_ok else "unavailable"
    )
