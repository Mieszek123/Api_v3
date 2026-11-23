"""Logowanie z parą tokenów: krótki access token (JWT) + długi refresh token z rotacją.

Zastępuje login z fastapi-users (get_auth_router), bo ten zwraca tylko access token.
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_users.router.common import ErrorCode
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_async_session
from app.models import RefreshToken, User
from app.users import (
    UserManager,
    current_active_user,
    get_jwt_strategy,
    get_user_manager,
    require_verified_email,
    revoke_refresh_tokens,
)

REFRESH_TOKEN_LIFETIME = timedelta(days=14)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_tokens(session: AsyncSession, user: User, family_id: uuid.UUID) -> TokenPair:
    """Nowy refresh token (w bazie tylko hash) + nowy access token JWT."""
    raw = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            family_id=family_id,
            expires_at=datetime.now(timezone.utc) + REFRESH_TOKEN_LIFETIME,
        )
    )
    await session.commit()
    access_token = await get_jwt_strategy().write_token(user)
    return TokenPair(access_token=access_token, refresh_token=raw)


router = APIRouter()


@router.post("/login", response_model=TokenPair, name="auth:jwt.login")
async def login(
    request: Request,
    credentials: OAuth2PasswordRequestForm = Depends(),
    user_manager: UserManager = Depends(get_user_manager),
    session: AsyncSession = Depends(get_async_session),
):
    user = await user_manager.authenticate(credentials)
    # ten sam błąd co w fastapi-users: złe hasło i nieaktywne konto wyglądają tak samo
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=ErrorCode.LOGIN_BAD_CREDENTIALS)
    if require_verified_email() and not user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=ErrorCode.LOGIN_USER_NOT_VERIFIED)
    # sprzątanie przy okazji logowania: wygasłe tokeny tego usera są już bezużyteczne
    # (unieważnione, ale ważne jeszcze zostają, bo są potrzebne do wykrywania ponownego użycia)
    # shortcut: tokeny userów, którzy już się nie logują, zostają; przy dużej tabeli dodać okresowy DELETE dla wszystkich
    await session.execute(
        delete(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.expires_at < func.now())
    )
    tokens = await issue_tokens(session, user, family_id=uuid.uuid4())
    await user_manager.on_after_login(user, request)
    return tokens


@router.post("/refresh", response_model=TokenPair, name="auth:jwt.refresh")
async def refresh(data: RefreshRequest, session: AsyncSession = Depends(get_async_session)):
    """Wymienia refresh token na nową parę; stary przestaje działać (rotacja)."""
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="REFRESH_TOKEN_INVALID")
    # FOR UPDATE: dwa równoległe żądania z tym samym tokenem nie dostaną obu nowych par
    token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(data.refresh_token)).with_for_update()
    )
    if token is None:
        raise invalid

    now = datetime.now(timezone.utc)
    if token.revoked_at is not None:
        # zużyty token użyty drugi raz = ktoś go skopiował; unieważniamy całą rodzinę (i złodzieja, i właściciela)
        await revoke_refresh_tokens(session, RefreshToken.family_id == token.family_id)
        raise invalid
    if token.expires_at <= now:
        raise invalid

    user = await session.get(User, token.user_id)
    if user is None or not user.is_active or (require_verified_email() and not user.is_verified):
        raise invalid

    token.revoked_at = now
    return await issue_tokens(session, user, token.family_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, name="auth:jwt.logout")
async def logout(data: RefreshRequest, session: AsyncSession = Depends(get_async_session)):
    """Wylogowanie tego urządzenia: unieważnia rodzinę podanego refresh tokenu.

    Zawsze 204, nawet dla nieznanego tokenu, żeby nie zdradzać, czy token istnieje.
    Access token działa dalej do końca swoich 15 min, więc frontend musi go usunąć sam.
    """
    family_id = await session.scalar(
        select(RefreshToken.family_id).where(RefreshToken.token_hash == hash_token(data.refresh_token))
    )
    if family_id is not None:
        await revoke_refresh_tokens(session, RefreshToken.family_id == family_id)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT, name="auth:jwt.logout_all")
async def logout_all(user: User = Depends(current_active_user), session: AsyncSession = Depends(get_async_session)):
    """Wylogowanie ze wszystkich urządzeń (wymaga access tokenu)."""
    await revoke_refresh_tokens(session, RefreshToken.user_id == user.id)
