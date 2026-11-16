from decimal import Decimal
from typing import Any

import strawberry

from sqlalchemy.exc import DBAPIError, IntegrityError
from strawberry.permission import BasePermission
from strawberry.types import Info


def require_superuser(info: Info) -> None:
    current_user = info.context["user"]
    if current_user is None or not current_user.is_superuser:
        raise PermissionError("Forbidden")


class IsSelfOrSuperuser(BasePermission):
    """Pole widzi tylko właściciel konta albo superuser. source = obiekt UserType."""

    message = "Forbidden"

    def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        current_user = info.context["user"]
        if current_user is None:
            return False
        return current_user.is_superuser or current_user.id == source.id


def require_user(info: Info):
    current_user = info.context["user"]
    if current_user is None:
        raise PermissionError("Not authenticated")
    return current_user


async def get_owned(session, model, obj_id, current_user, owner_attr="owner_id"):
    """Zwraca obiekt, jeśli current_user jest jego właścicielem (owner_attr) albo superuserem."""
    obj = await session.get(model, obj_id)
    # ten sam błąd dla nie ma i nie owner
    if obj is None or (getattr(obj, owner_attr) != current_user.id and not current_user.is_superuser):
        raise PermissionError("Not found or forbidden")
    return obj


async def get_or_forbidden(session, model, obj_id):
    """Obiekt bez własnego właściciela (dziecko); uprawnienia sprawdza się potem na rodzicu."""
    obj = await session.get(model, obj_id)
    if obj is None:
        raise PermissionError("Not found or forbidden")
    return obj


async def commit_or_error(session, message: str) -> None:
    """Commit; błędy bazy zamienia na czytelne, bez SQL i parametrów w odpowiedzi.

    IntegrityError: unique, NOT NULL, FK. Pozostałe DBAPIError: za długi tekst, liczba poza zakresem kolumny.
    """
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ValueError(message)
    except DBAPIError:  # asyncpg zgłasza za długi tekst / overflow jako ogólny DBAPIError, nie DataError
        await session.rollback()
        raise ValueError("Value too long or out of range")


def require_min(value, minimum, name: str) -> None:
    """Walidacja dolnej granicy; None i UNSET (pole niewysłane / puste) pomija."""
    if value is None or value is strawberry.UNSET:
        return
    # Decimal("NaN") przy porównaniu rzuca InvalidOperation, a Postgres numeric przyjąłby NaN
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError(f"{name} must be a finite number")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def require_aware(*values) -> None:
    """Data bez strefy czasowej zapisałaby się w strefie serwera, więc ją odrzucamy."""
    for value in values:
        if value is not None and value is not strawberry.UNSET and value.tzinfo is None:
            raise ValueError("Datetime must include a timezone offset")
