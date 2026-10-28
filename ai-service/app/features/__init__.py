"""Дипломные функции ИИ-сервиса и их подключение по флагам редакции.

Каждый роутер подключается, только если включён хотя бы один из его флагов
(shared/features.json + FEATURE_<ИМЯ>); иначе его адреса отвечают 404.
"""

from __future__ import annotations

from collections.abc import Mapping

# (флаги — достаточно любого, модуль с объектом `router`)
FEATURE_ROUTERS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("saw", "vikor"), "app.routers.consensus"),
    (("ahp",), "app.routers.ahp"),
    (("sensitivity",), "app.routers.sensitivity"),
    (("route",), "app.features.route.router"),
    (("ai_explanation",), "app.features.explain.router"),
    (("profile_learning",), "app.features.learning.router"),
)


def enabled_feature_routers(features: Mapping[str, bool]) -> list[str]:
    return [module for flags, module in FEATURE_ROUTERS if any(features.get(f) for f in flags)]
