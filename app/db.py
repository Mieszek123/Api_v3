import os
from collections.abc import AsyncGenerator
from functools import cache

from dotenv import load_dotenv
from fastapi import Depends
from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import User

load_dotenv()


# DATABASE_URL czytamy dopiero przy pierwszej sesji, nie przy imporcie:
# skrypty (np. export schematu) i CI mogą importować app bez bazy i bez dummy env
@cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(create_async_engine(os.environ["DATABASE_URL"]), expire_on_commit=False)


def async_session_maker() -> AsyncSession:
    return _session_factory()()


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session


async def get_user_db(session: AsyncSession = Depends(get_async_session)):
    yield SQLAlchemyUserDatabase(session, User)