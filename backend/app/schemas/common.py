"""Общие схемы ответов: страница списка, краткие ссылки на объекты, ошибка."""

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorResponse(BaseModel):
    detail: str = Field(description="Текст ошибки на русском языке")
    code: str
    fields: dict[str, str] | None = None


class CountryRef(ApiModel):
    id: int
    name: str


class CityRef(ApiModel):
    id: int
    name: str
    country: CountryRef


class CodeName(ApiModel):
    code: str
    name: str


class IdCodeName(ApiModel):
    id: int
    code: str
    name: str
