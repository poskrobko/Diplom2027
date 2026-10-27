"""Зависимости FastAPI для аутентификации и ролевого доступа."""

from collections.abc import Awaitable, Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import AppError
from app.models import User
from app.security.tokens import TokenError, decode_access_token

# Иерархия ролей: каждая следующая включает права предыдущей.
ROLE_RANK = {"tourist": 1, "expert": 2, "admin": 3}

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Требуется вход в систему") -> AppError:
    return AppError(401, "unauthorized", detail)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (TokenError, ValueError):
        raise _unauthorized("Сеанс истёк или токен недействителен, войдите снова") from None
    user = await session.get(User, user_id)
    if user is None:
        raise _unauthorized("Сеанс истёк или токен недействителен, войдите снова")
    if not user.is_active:
        raise AppError(403, "user_blocked", "Учётная запись заблокирована")
    return user


def require_role(min_role: str) -> Callable[..., Awaitable[User]]:
    """Доступ для роли `min_role` и всех старших ролей (роль читается из БД, а не из токена)."""
    needed = ROLE_RANK[min_role]

    async def dependency(user: User = Depends(get_current_user)) -> User:
        if ROLE_RANK.get(user.role, 0) < needed:
            raise AppError(403, "forbidden", "Недостаточно прав для выполнения операции")
        return user

    return dependency


require_tourist = require_role("tourist")
require_expert = require_role("expert")
require_admin = require_role("admin")
