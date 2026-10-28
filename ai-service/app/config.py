"""Настройки ИИ-сервиса (читаются из корневого .env) и флаги функций редакции."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parent
ENV_FILE = REPO_ROOT / ".env"
DEFAULT_SHARED_DIR = REPO_ROOT / "shared"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    ai_service_host: str = "127.0.0.1"
    ai_service_port: int = 8100
    ai_service_token: SecretStr = SecretStr("")
    edition: Literal["coursework", "diploma"] = "coursework"

    ollama_url: str = "http://127.0.0.1:11434"
    llm_provider: Literal["ollama", "openai_compatible"] = "ollama"
    llm_model: str = "qwen3:4b"
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    embed_model: str = "bge-m3"
    embed_dim: int = 1024
    llm_timeout_s: float = 60.0
    embed_timeout_s: float = 30.0
    health_timeout_s: float = 3.0

    llm_max_concurrency: int = Field(default=1, ge=1)
    max_text_length: int = 1000
    parse_hybrid: bool = True  # дополнять пропуски LLM разбором по правилам
    embed_batch_size: int = Field(default=64, ge=1, le=64)

    breaker_failure_threshold: int = 3
    breaker_recovery_s: float = 30.0

    embed_cache_size: int = 10_000
    parse_cache_size: int = 1_000
    parse_cache_ttl_s: float = 3600.0
    explain_cache_size: int = 500
    explain_cache_ttl_s: float = 3600.0

    shared_dir: Path = DEFAULT_SHARED_DIR


def _env_flag(value: str | None) -> bool | None:
    if value is None:
        return None
    v = value.strip().lower()
    if v in {"1", "true", "yes", "on", "да"}:
        return True
    if v in {"0", "false", "no", "off", "нет"}:
        return False
    return None


def resolve_features(
    edition: str,
    shared_dir: Path,
    overrides: dict[str, str | None] | None = None,
) -> dict[str, bool]:
    """Флаги редакции из shared/features.json + переопределения FEATURE_<ИМЯ>.

    Приоритет: переменные окружения процесса > .env > набор редакции.
    """
    data = json.loads((shared_dir / "features.json").read_text(encoding="utf-8"))
    enabled = set(data["editions"].get(edition, []))
    flags = {name: name in enabled for name in data["features"]}
    if overrides is None:
        overrides = {}
        if ENV_FILE.exists():
            overrides.update({k: v for k, v in dotenv_values(ENV_FILE).items() if k.startswith("FEATURE_")})
        overrides.update({k: v for k, v in os.environ.items() if k.startswith("FEATURE_")})
    for key, raw in overrides.items():
        name = key.removeprefix("FEATURE_").lower()
        flag = _env_flag(raw)
        if name in flags and flag is not None:
            flags[name] = flag
    return flags


@lru_cache
def get_settings() -> Settings:
    return Settings()
