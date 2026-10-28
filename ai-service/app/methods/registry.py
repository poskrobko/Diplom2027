"""Реестр методов МПР.

Каждый метод — отдельный модуль `app/methods/<code>.py`, который при импорте вызывает
`register(code, name, description, flag)`. Базовый метод курсовой (TOPSIS) регистрируется
всегда; дипломные модули импортируются только при включённом флаге редакции
(shared/features.json + FEATURE_<ИМЯ>).
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.errors import MethodUnavailableError
from app.methods.base import RankProblem

log = logging.getLogger("ai_service.methods")

RankFunc = Callable[[RankProblem], dict]


@dataclass(frozen=True)
class MethodSpec:
    code: str
    name: str
    description: str
    flag: str | None  # None — метод входит в любую редакцию
    func: RankFunc


_REGISTRY: dict[str, MethodSpec] = {}

# Всегда загружаемые модули (редакция coursework).
BASE_METHOD_MODULES = ("app.methods.topsis",)

# Модули дипломных методов: флаг → модуль. Импортируются только при включённом флаге.
OPTIONAL_METHOD_MODULES: dict[str, str] = {
    "saw": "app.methods.saw",
    "vikor": "app.methods.vikor",
    "ahp": "app.methods.ahp",
    "sensitivity": "app.methods.sensitivity",
}


def register(code: str, name: str, description: str, flag: str | None = None) -> Callable[[RankFunc], RankFunc]:
    def decorator(func: RankFunc) -> RankFunc:
        _REGISTRY[code] = MethodSpec(code, name, description, flag, func)
        return func

    return decorator


def unregister(code: str) -> None:
    _REGISTRY.pop(code, None)


def load_methods(features: Mapping[str, bool]) -> None:
    for module in BASE_METHOD_MODULES:
        importlib.import_module(module)
    for flag, module in OPTIONAL_METHOD_MODULES.items():
        if not features.get(flag):
            continue
        try:
            importlib.import_module(module)
        except ModuleNotFoundError:
            log.warning("Флаг «%s» включён, но модуль %s ещё не реализован", flag, module)


def is_enabled(spec: MethodSpec, features: Mapping[str, bool]) -> bool:
    return spec.flag is None or bool(features.get(spec.flag))


def _position(spec: MethodSpec) -> tuple[int, int]:
    # Стабильный порядок в /v1/methods: базовые методы, затем дипломные в порядке OPTIONAL_METHOD_MODULES,
    # независимо от того, в каком порядке модули были импортированы.
    if spec.flag is None:
        return (0, 0)
    flags = list(OPTIONAL_METHOD_MODULES)
    return (1, flags.index(spec.flag) if spec.flag in flags else len(flags))


def available_methods(features: Mapping[str, bool]) -> list[MethodSpec]:
    return sorted((s for s in _REGISTRY.values() if is_enabled(s, features)), key=_position)


def get_method(code: str, features: Mapping[str, bool]) -> MethodSpec:
    spec = _REGISTRY.get(code)
    if spec is None or not is_enabled(spec, features):
        raise MethodUnavailableError(code)
    return spec
