"""Аутентификация (раздел 2 контракта 03)."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.models import User
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserOut
from app.security.deps import get_current_user
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["Аутентификация"])


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post(
    "/register",
    response_model=TokenPair,
    status_code=status.HTTP_201_CREATED,
    responses=errors(409, 422),
    summary="Регистрация туриста",
)
async def register(body: RegisterRequest, session: AsyncSession = Depends(get_session)) -> TokenPair:
    return await auth_service.register(session, body.email, body.password, body.full_name)


@router.post("/login", response_model=TokenPair, responses=errors(401, 403, 429), summary="Вход")
async def login(body: LoginRequest, request: Request, session: AsyncSession = Depends(get_session)) -> TokenPair:
    return await auth_service.login(session, body.email, body.password, client_ip(request))


@router.post("/refresh", response_model=TokenPair, responses=errors(401, 403), summary="Обновление токенов")
async def refresh(body: RefreshRequest, session: AsyncSession = Depends(get_session)) -> TokenPair:
    return await auth_service.refresh(session, body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=errors(401), summary="Выход")
async def logout(
    body: RefreshRequest, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> Response:
    await auth_service.logout(session, user, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut, responses=errors(401, 403), summary="Текущий пользователь")
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return auth_service.user_out(user)
