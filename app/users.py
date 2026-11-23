import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, Request
from fastapi_users import BaseUserManager, FastAPIUsers, InvalidPasswordException, UUIDIDMixin, models, schemas
from fastapi_users.authentication import (
    AuthenticationBackend,
    BearerTransport,
    JWTStrategy,
)
from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy import update

from app.db import User, get_user_db
from app.mail import reset_password_mail, send_mail, verify_email_mail
from app.models import RefreshToken


def get_secret(name: str) -> str:
    """Sekret z env czytany przy użyciu, nie przy imporcie.

    Osobny klucz dla JWT / resetu / weryfikacji: wyciek jednego nie pozwala podrobić pozostałych.
    """
    # shortcut: brak JWT_SECRET/RESET_SECRET/VERIFY_SECRET = stary wspólny SECRET; usunąć fallback, gdy prod ma wszystkie trzy
    return os.environ.get(name) or os.environ["SECRET"]

logger = logging.getLogger(__name__)

# krótko, bo access tokenu (JWT) nie da się unieważnić; dłuższą sesję daje refresh token (app/auth_tokens.py)
ACCESS_TOKEN_LIFETIME_SECONDS = 15 * 60



def require_verified_email() -> bool:
    """REQUIRE_VERIFIED_EMAIL=1: bez potwierdzonego maila nie da się zalogować ani odświeżyć tokenu.

    Domyślnie wyłączone, dopóki maile naprawdę nie wychodzą (inaczej nowi userzy nie mieliby jak się zweryfikować).
    """
    return os.getenv("REQUIRE_VERIFIED_EMAIL") == "1"


MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
# shortcut: krótka lista najpopularniejszych haseł; przy większej skali sprawdzać top-10k albo Have I Been Pwned
COMMON_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890", "11111111",
    "qwerty123", "qwertyuiop", "iloveyou", "admin123", "letmein1", "welcome1", "abc12345",
    "haslo123", "haslo1234", "zaq12wsx", "polska123", "testforge", "changeme",
}


async def revoke_refresh_tokens(session, *conditions) -> None:
    """Unieważnia aktywne refresh tokeny spełniające warunki (np. user_id albo family_id) i commituje."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_(None), *conditions)
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await session.commit()


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    @property
    def reset_password_token_secret(self) -> str:
        return get_secret("RESET_SECRET")

    @property
    def verification_token_secret(self) -> str:
        return get_secret("VERIFY_SECRET")

    async def validate_password(self, password: str, user: schemas.UC | User) -> None:
        """Wołane przez fastapi-users przy rejestracji, zmianie i resecie hasła."""
        if len(password) < MIN_PASSWORD_LENGTH:
            raise InvalidPasswordException(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
        if len(password) > MAX_PASSWORD_LENGTH:
            raise InvalidPasswordException(f"Password must be at most {MAX_PASSWORD_LENGTH} characters")
        if password.lower() in COMMON_PASSWORDS:
            raise InvalidPasswordException("Password is too common")
        email_name = user.email.split("@")[0].lower()
        if len(email_name) >= 3 and email_name in password.lower():
            raise InvalidPasswordException("Password must not contain your email")

    async def on_after_update(self, user: User, update_dict: dict[str, Any], request: Request | None = None):
        # nowe hasło = wyloguj wszystkie urządzenia (ktoś mógł znać stare)
        if "password" in update_dict:
            await revoke_refresh_tokens(self.user_db.session, RefreshToken.user_id == user.id)

    async def on_after_reset_password(self, user: User, request: Request | None = None):
        await revoke_refresh_tokens(self.user_db.session, RefreshToken.user_id == user.id)

    async def on_after_register(self, user: User, request: Request | None = None):
        logger.info("User %s has registered.", user.id)
        # od razu mail z linkiem weryfikacyjnym (token generuje request_verify -> on_after_request_verify)
        await self.request_verify(user, request)

    async def on_after_forgot_password(
        self, user: User, token: str, request: Request | None = None
    ):
        # tokenu nie logujemy: kto ma dostęp do logów, mógłby przejąć konto
        logger.info("User %s requested a password reset.", user.id)
        await send_mail(reset_password_mail(user.email, token))

    async def on_after_request_verify(
        self, user: User, token: str, request: Request | None = None
    ):
        logger.info("User %s requested verification.", user.id)
        await send_mail(verify_email_mail(user.email, token))


async def get_user_manager(user_db: SQLAlchemyUserDatabase = Depends(get_user_db)):
    yield UserManager(user_db)


bearer_transport = BearerTransport(tokenUrl="auth/jwt/login")


def get_jwt_strategy() -> JWTStrategy[models.UP, models.ID]:
    return JWTStrategy(secret=get_secret("JWT_SECRET"), lifetime_seconds=ACCESS_TOKEN_LIFETIME_SECONDS)


auth_backend = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])

current_active_user = fastapi_users.current_user(active=True)

