"""Служебные таблицы: журнал вызовов ИИ-сервиса и резервные копии."""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, IdPk


class AICallLog(Base):
    """Метаданные вызова ИИ-сервиса (без пользовательских текстов)."""

    __tablename__ = "ai_call_log"
    __table_args__ = (CheckConstraint("status IN ('ok', 'fallback', 'error')", name="status"),)

    id: Mapped[IdPk]
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    operation: Mapped[str] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    cached: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class Backup(Base):
    __tablename__ = "backups"
    __table_args__ = (CheckConstraint("status IN ('ok', 'error')", name="status"),)

    id: Mapped[IdPk]
    file_name: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[CreatedAt]
    error_text: Mapped[str | None] = mapped_column(Text)
