"""Единый формат ошибок API: {detail, code, fields} с текстом на русском."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services.formatting import fmt_number, plural

log = logging.getLogger(__name__)


class AppError(Exception):
    """Ожидаемая бизнес-ошибка с HTTP-статусом и машинным кодом."""

    def __init__(self, status: int, code: str, detail: str, fields: dict[str, str] | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.fields = fields


def not_found(detail: str = "Объект не найден") -> AppError:
    return AppError(404, "not_found", detail)


def validation_failed(fields: dict[str, str], detail: str = "Проверьте правильность заполнения полей") -> AppError:
    return AppError(422, "validation_error", detail, fields)


def ai_unavailable(detail: str = "Интеллектуальный сервис недоступен, повторите попытку позже") -> AppError:
    return AppError(503, "ai_unavailable", detail)


def error_body(detail: str, code: str, fields: dict[str, str] | None = None) -> dict[str, Any]:
    return {"detail": detail, "code": code, "fields": fields}


_HTTP_DEFAULTS: dict[int, tuple[str, str]] = {
    400: ("bad_request", "Некорректный запрос"),
    401: ("unauthorized", "Требуется вход в систему"),
    403: ("forbidden", "Недостаточно прав"),
    404: ("not_found", "Ресурс не найден"),
    405: ("method_not_allowed", "Метод не поддерживается"),
    409: ("conflict", "Конфликт данных"),
    429: ("too_many_requests", "Слишком много запросов"),
}


def _ctx(err: dict[str, Any], key: str) -> Any:
    return (err.get("ctx") or {}).get(key)


def _num(err: dict[str, Any], key: str) -> str:
    value = _ctx(err, key)
    return fmt_number(value, 2) if isinstance(value, int | float) else str(value)


def translate_error(err: dict[str, Any]) -> str:
    """Перевод ошибки Pydantic на русский язык."""
    kind = err.get("type", "")
    if kind == "missing":
        return "Обязательное поле"
    if kind in {"value_error", "assertion_error"}:
        msg = str(err.get("msg", ""))
        for prefix in ("Value error, ", "Assertion failed, "):
            msg = msg.removeprefix(prefix)
        return msg or "Недопустимое значение"
    if kind == "greater_than_equal":
        return f"Значение должно быть не меньше {_num(err, 'ge')}"
    if kind == "greater_than":
        return f"Значение должно быть больше {_num(err, 'gt')}"
    if kind == "less_than_equal":
        return f"Значение должно быть не больше {_num(err, 'le')}"
    if kind == "less_than":
        return f"Значение должно быть меньше {_num(err, 'lt')}"
    if kind == "string_too_short":
        n = _ctx(err, "min_length") or 0
        return f"Минимальная длина — {n} {plural(n, 'символ', 'символа', 'символов')}"
    if kind == "string_too_long":
        n = _ctx(err, "max_length") or 0
        return f"Максимальная длина — {n} {plural(n, 'символ', 'символа', 'символов')}"
    if kind == "too_short":
        n = _ctx(err, "min_length") or 0
        return f"Нужно не менее {n} {plural(n, 'элемента', 'элементов', 'элементов')}"
    if kind == "too_long":
        n = _ctx(err, "max_length") or 0
        return f"Допускается не более {n} {plural(n, 'элемента', 'элементов', 'элементов')}"
    if kind in {"int_parsing", "int_type", "int_from_float"}:
        return "Должно быть целым числом"
    if kind in {"float_parsing", "float_type", "decimal_parsing", "decimal_type"}:
        return "Должно быть числом"
    if kind in {"bool_parsing", "bool_type"}:
        return "Должно быть логическим значением"
    if kind in {"string_type"}:
        return "Должно быть строкой"
    if kind in {"list_type"}:
        return "Должно быть списком"
    if kind in {"dict_type", "model_type", "model_attributes_type"}:
        return "Должно быть объектом"
    if kind in {"literal_error", "enum"}:
        return "Недопустимое значение"
    if kind == "extra_forbidden":
        return "Неизвестное поле"
    if kind in {"json_invalid", "json_type"}:
        return "Некорректный JSON"
    if kind == "string_pattern_mismatch":
        return "Неверный формат"
    return "Недопустимое значение"


def validation_fields(errors: list[dict[str, Any]]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for err in errors:
        loc = list(err.get("loc", ()))
        if loc and loc[0] in {"body", "query", "path", "header", "cookie"}:
            loc = loc[1:]
        key = ".".join(str(part) for part in loc) or "body"
        fields.setdefault(key, translate_error(err))
    return fields


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(error_body(exc.detail, exc.code, exc.fields), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        body = error_body(
            "Проверьте правильность заполнения полей", "validation_error", validation_fields(list(exc.errors()))
        )
        return JSONResponse(body, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, default = _HTTP_DEFAULTS.get(exc.status_code, ("error", "Ошибка запроса"))
        detail = exc.detail if isinstance(exc.detail, str) and _is_russian(exc.detail) else default
        return JSONResponse(error_body(detail, code), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Необработанная ошибка: %s", type(exc).__name__)
        return JSONResponse(error_body("Внутренняя ошибка сервера", "internal_error"), status_code=500)


def _is_russian(text: str) -> bool:
    return any("а" <= ch.lower() <= "я" or ch.lower() == "ё" for ch in text)
