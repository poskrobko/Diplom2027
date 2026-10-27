"""Схемы аутентификации и пользователя."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ApiModel
from app.security.passwords import PASSWORD_RULE, is_strong_password

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

Role = Literal["tourist", "expert", "admin"]


def normalize_email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise ValueError("Некорректный адрес электронной почты")
    return value


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(max_length=128)
    full_name: str = Field(min_length=1, max_length=200)

    _email = field_validator("email")(normalize_email)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        if not is_strong_password(value):
            raise ValueError(PASSWORD_RULE)
        return value

    @field_validator("full_name")
    @classmethod
    def _full_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Укажите имя")
        return value


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return value.strip().lower()


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=200)


class UserOut(ApiModel):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut
