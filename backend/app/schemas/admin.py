"""Схемы администрирования."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.auth import Role


class UserPatch(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


class CriterionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    is_active: bool | None = None


class AILogEntry(BaseModel):
    id: int
    created_at: datetime
    user_email: str | None
    operation: str
    provider: str | None
    model: str | None
    status: str
    cached: bool
    latency_ms: int | None
    error_text: str | None


class OperationStats(BaseModel):
    total: int
    ok: int
    fallback: int
    error: int
    avg_latency_ms: float | None


class AILogStats(BaseModel):
    total: int
    ok: int
    fallback: int
    error: int
    avg_latency_ms: float | None
    by_operation: dict[str, OperationStats]


class BackupOut(BaseModel):
    id: int
    file_name: str
    size_bytes: int | None
    status: str
    created_at: datetime
    created_by_email: str | None
    error_text: str | None = None


class SystemInfo(BaseModel):
    edition: str
    features: dict[str, bool]
    db: dict[str, Any]
    ai_service: dict[str, Any]
