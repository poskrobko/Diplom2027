"""Настройки сервера: читаются из корневого .env и переменных окружения."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
SHARED_DIR = ROOT_DIR / "shared"
ENV_FILE = ROOT_DIR / ".env"

DEV_ORIGIN = "http://localhost:5173"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    edition: Literal["coursework", "diploma"] = "coursework"
    app_origin: str = "https://localhost:8443"

    database_url: str = ""
    test_database_url: str = ""

    jwt_secret: str = ""
    data_encryption_key: str = ""
    backup_encryption_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 14

    ai_service_url: str = "http://127.0.0.1:8100"
    ai_service_token: str = ""
    embed_model: str = "bge-m3"
    # Автоматический пересчёт вектора достопримечательности после сохранения (best effort).
    auto_embed: bool = True

    pg_bin: str = r"C:\Program Files\PostgreSQL\17\bin"
    backups_dir: Path = Field(default=ROOT_DIR / "backups")
    backups_keep: int = 14

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.app_origin]
        if DEV_ORIGIN not in origins:
            origins.append(DEV_ORIGIN)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


def read_env_overrides() -> dict[str, str]:
    """Переменные FEATURE_* из .env и окружения (окружение приоритетнее)."""
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        values.update({k: v for k, v in dotenv_values(ENV_FILE).items() if v is not None})
    values.update(os.environ)
    return {k.upper(): v for k, v in values.items() if k.upper().startswith("FEATURE_")}
