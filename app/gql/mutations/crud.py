"""Zapis do bazy w mutacjach: commit z czytelnym błędem oraz wspólny przebieg update / delete zasobów."""

from sqlalchemy.exc import DBAPIError, IntegrityError

from app.access import get_manageable
from app.db import async_session_maker
from app.gql.types import apply_input, model_to_type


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


async def update_resource(current_user, model, obj_id, data, type_cls, error_message: str):
    async with async_session_maker() as session:
        obj = await get_manageable(session, model, obj_id, current_user)
        apply_input(obj, data)
        await commit_or_error(session, error_message)
        await session.refresh(obj)

    return model_to_type(type_cls, obj)


async def delete_resource(current_user, model, obj_id) -> bool:
    async with async_session_maker() as session:
        obj = await get_manageable(session, model, obj_id, current_user)
        await session.delete(obj)
        await session.commit()

    return True
