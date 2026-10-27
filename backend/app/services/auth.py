"""Регистрация, вход, ротация refresh-токенов (06-security.md §1)."""

import secrets
import string
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import RefreshToken, User
from app.schemas.auth import TokenPair, UserOut
from app.security.crypto import decrypt_str, encrypt_str
from app.security.passwords import hash_password, needs_rehash, verify_password
from app.security.rate_limit import login_limiter
from app.security.tokens import create_access_token, hash_refresh_token, new_refresh_token, refresh_expiry


def _invalid_refresh() -> AppError:
    return AppError(401, "invalid_token", "Сеанс истёк, войдите снова")


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=decrypt_str(user.full_name_enc),
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


async def _issue_tokens(session: AsyncSession, user: User) -> TokenPair:
    access, expires_in = create_access_token(user.id, user.role)
    refresh = new_refresh_token()
    session.add(RefreshToken(user_id=user.id, token_hash=hash_refresh_token(refresh), expires_at=refresh_expiry()))
    await session.commit()
    await session.refresh(user)
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in, user=user_out(user))


async def create_user(session: AsyncSession, email: str, password: str, full_name: str, role: str = "tourist") -> User:
    exists = await session.scalar(select(User.id).where(User.email == email))
    if exists is not None:
        raise AppError(
            409, "email_taken", "Пользователь с таким email уже зарегистрирован", {"email": "Email уже занят"}
        )
    user = User(email=email, password_hash=hash_password(password), full_name_enc=encrypt_str(full_name), role=role)
    session.add(user)
    await session.flush()
    return user


async def register(session: AsyncSession, email: str, password: str, full_name: str) -> TokenPair:
    user = await create_user(session, email, password, full_name)
    user.last_login_at = datetime.now(UTC)
    return await _issue_tokens(session, user)


async def login(session: AsyncSession, email: str, password: str, ip: str) -> TokenPair:
    if login_limiter.is_blocked(ip, email):
        raise AppError(429, "too_many_attempts", "Слишком много попыток, повторите позже")
    user = await session.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(user.password_hash, password):
        login_limiter.register_failure(ip, email)
        raise AppError(401, "invalid_credentials", "Неверный email или пароль")
    if not user.is_active:
        raise AppError(403, "user_blocked", "Учётная запись заблокирована")
    login_limiter.reset(ip, email)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = datetime.now(UTC)
    return await _issue_tokens(session, user)


async def revoke_all(session: AsyncSession, user_id: int) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def refresh(session: AsyncSession, token: str) -> TokenPair:
    """Ротация: старый токен отзывается; повторное использование отозванного — отзыв всех токенов."""
    record = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token)).with_for_update()
    )
    if record is None:
        raise _invalid_refresh()
    if record.revoked_at is not None:
        await revoke_all(session, record.user_id)
        await session.commit()
        raise AppError(401, "token_reused", "Токен уже использован: в целях безопасности все сеансы завершены")
    if record.expires_at <= datetime.now(UTC):
        raise _invalid_refresh()
    user = await session.get(User, record.user_id)
    if user is None:
        raise _invalid_refresh()
    if not user.is_active:
        raise AppError(403, "user_blocked", "Учётная запись заблокирована")
    record.revoked_at = datetime.now(UTC)
    return await _issue_tokens(session, user)


async def logout(session: AsyncSession, user: User, token: str) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(token),
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


def generate_password(length: int = 16) -> str:
    """Случайный пароль, удовлетворяющий политике (буквы и цифры)."""
    alphabet = string.ascii_letters + string.digits
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isalpha() for c in value) and any(c.isdigit() for c in value):
            return value


DEMO_USERS = (
    ("admin@tourpodbor.by", "Администратор системы", "admin"),
    ("expert@tourpodbor.by", "Эксперт по направлениям", "expert"),
    ("tourist@tourpodbor.by", "Демонстрационный турист", "tourist"),
)


async def create_demo_users(session: AsyncSession) -> list[tuple[str, str, str]]:
    """Создаёт отсутствующих демо-пользователей; возвращает (email, роль, пароль) только созданных."""
    created = []
    for email, name, role in DEMO_USERS:
        if await session.scalar(select(User.id).where(User.email == email)) is not None:
            continue
        password = generate_password()
        await create_user(session, email, password, name, role)
        created.append((email, role, password))
    await session.commit()
    return created
