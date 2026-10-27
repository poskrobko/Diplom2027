"""Общие элементы роутеров: параметры пагинации, описания ошибок для OpenAPI."""

from dataclasses import dataclass

from fastapi import Query

from app.schemas.common import ErrorResponse


@dataclass
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination(
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(20, ge=1, le=100, description="Размер страницы"),
) -> Pagination:
    return Pagination(page, page_size)


def errors(*codes: int) -> dict[int | str, dict]:
    return {code: {"model": ErrorResponse} for code in codes}
