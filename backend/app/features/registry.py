"""Реестр опциональных роутеров и методов МПР.

Каждая дипломная функция — отдельный пакет app/features/<flag>/ с объектом `router`.
Роутер подключается к приложению только при включённом флаге. В курсовой ни один
дипломный пакет не реализован, поэтому реестр лишь описывает точки расширения.
"""

import importlib
import logging
from dataclasses import dataclass

from fastapi import FastAPI

from app.features.flags import feature_flags

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class OptionalRouter:
    flag: str
    module: str  # путь к модулю с атрибутом `router`
    prefix: str


@dataclass(frozen=True)
class MethodInfo:
    code: str
    name: str
    flag: str | None  # None — метод доступен всегда


# Точки расширения дипломной редакции (модули появятся при разработке диплома).
OPTIONAL_ROUTERS: tuple[OptionalRouter, ...] = tuple(
    OptionalRouter(flag, f"app.features.{flag}.router", "/api")
    for flag in (
        "ahp",
        "sensitivity",
        "route",
        "ai_explanation",
        "profile_learning",
        "multi_profiles",
        "selection_compare",
        "kb_import",
        "osm_lookup",
        "kb_completeness",
        "catalog_map",
    )
)

METHODS: tuple[MethodInfo, ...] = (
    MethodInfo("topsis", "TOPSIS", None),
    MethodInfo("saw", "SAW", "saw"),
    MethodInfo("vikor", "VIKOR", "vikor"),
)


def enabled_methods() -> list[MethodInfo]:
    flags = feature_flags()
    return [m for m in METHODS if m.flag is None or flags.get(m.flag, False)]


def method_name(code: str) -> str:
    return next((m.name for m in METHODS if m.code == code), code.upper())


def include_optional_routers(app: FastAPI) -> list[str]:
    """Подключает роутеры включённых функций; возвращает список подключённых флагов."""
    flags = feature_flags()
    included: list[str] = []
    for item in OPTIONAL_ROUTERS:
        if not flags.get(item.flag):
            continue
        try:
            module = importlib.import_module(item.module)
        except ModuleNotFoundError:
            log.warning("Функция %s включена, но модуль %s не реализован", item.flag, item.module)
            continue
        app.include_router(module.router, prefix=item.prefix)
        included.append(item.flag)
    return included
