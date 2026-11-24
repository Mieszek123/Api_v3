"""Walidacja danych wejściowych, zanim trafią do bazy."""

from decimal import Decimal

import strawberry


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
