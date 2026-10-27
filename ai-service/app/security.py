"""Аутентификация межсервисного вызова по общему секрету X-Service-Token."""

from __future__ import annotations

import hmac

from fastapi import Header, Request

from app.errors import UnauthorizedError


def verify_token(expected: str, provided: str | None) -> bool:
    # Пустой секрет в конфигурации — отказ всем (fail closed).
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))


async def require_service_token(
    request: Request,
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
) -> None:
    expected = request.app.state.settings.ai_service_token.get_secret_value()
    if not verify_token(expected, x_service_token):
        raise UnauthorizedError()
