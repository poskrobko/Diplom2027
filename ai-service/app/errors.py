"""Единый формат ошибок API: {"detail": "текст на русском", "code": "..."}."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("ai_service")


class ServiceError(Exception):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


class UnauthorizedError(ServiceError):
    def __init__(self) -> None:
        super().__init__(401, "unauthorized", "Неверный или отсутствующий служебный токен X-Service-Token")


class MethodUnavailableError(ServiceError):
    def __init__(self, method: str) -> None:
        super().__init__(400, "method_unavailable", f"Метод «{method}» неизвестен или выключен в текущей редакции")


class EmbeddingsUnavailableError(ServiceError):
    def __init__(self, reason: str = "") -> None:
        text = "Модель эмбеддингов недоступна, повторите запрос позже"
        super().__init__(503, "embeddings_unavailable", f"{text} ({reason})" if reason else text)


class InputValidationError(ServiceError):
    def __init__(self, detail: str) -> None:
        super().__init__(422, "validation_error", detail)


_PYDANTIC_MESSAGES = {
    "missing": "обязательное поле отсутствует",
    "extra_forbidden": "лишнее поле",
    "string_too_short": "слишком короткая строка",
    "string_too_long": "слишком длинная строка",
    "too_short": "слишком мало элементов",
    "too_long": "слишком много элементов",
    "greater_than": "значение слишком мало",
    "greater_than_equal": "значение слишком мало",
    "less_than": "значение слишком велико",
    "less_than_equal": "значение слишком велико",
    "int_parsing": "ожидается целое число",
    "int_type": "ожидается целое число",
    "int_from_float": "ожидается целое число",
    "float_parsing": "ожидается число",
    "float_type": "ожидается число",
    "finite_number": "ожидается конечное число",
    "string_type": "ожидается строка",
    "bool_parsing": "ожидается логическое значение",
    "bool_type": "ожидается логическое значение",
    "list_type": "ожидается список",
    "dict_type": "ожидается объект",
    "model_type": "ожидается объект",
    "date_from_datetime_parsing": "ожидается дата ГГГГ-ММ-ДД",
    "date_parsing": "ожидается дата ГГГГ-ММ-ДД",
    "literal_error": "недопустимое значение",
    "enum": "недопустимое значение",
    "json_invalid": "некорректный JSON",
}


def describe_validation_errors(errors: list[dict]) -> str:
    parts: list[str] = []
    for err in errors[:5]:
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body",)]
        where = ".".join(loc) or "тело запроса"
        etype = err.get("type", "")
        if etype == "value_error":
            # Сообщения собственных валидаторов уже на русском.
            msg = str(err.get("ctx", {}).get("error", err.get("msg", "")))
        else:
            msg = _PYDANTIC_MESSAGES.get(etype, "недопустимое значение")
            limit = err.get("ctx", {})
            for key in ("ge", "gt", "le", "lt", "min_length", "max_length"):
                if key in limit:
                    msg += f" (ограничение: {limit[key]})"
                    break
        parts.append(f"«{where}»: {msg}")
    more = f" и ещё {len(errors) - 5}" if len(errors) > 5 else ""
    return "Ошибка в данных запроса: " + "; ".join(parts) + more


def _error(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail, "code": code})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def _service_error(_: Request, exc: ServiceError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, "validation_error", describe_validation_errors(list(exc.errors())))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return _error(404, "not_found", "Ресурс не найден")
        if exc.status_code == 405:
            return _error(405, "method_not_allowed", "Метод HTTP не поддерживается для этого адреса")
        return _error(exc.status_code, "http_error", "Ошибка обработки запроса")

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Необработанная ошибка: %s", type(exc).__name__)
        return _error(500, "internal_error", "Внутренняя ошибка интеллектуального сервиса")
