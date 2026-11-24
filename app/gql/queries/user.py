import strawberry
import uuid

from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.auth import require_superuser
from app.gql.types import UserLoginDataType, UserType, model_to_type, profile_to_type, role_to_type
from app.models import Role as RoleModel, User as UserModel


async def load_user_types(*where) -> list[UserType]:
    """Userzy z profilem, login_data i rolami w kilku zapytaniach (selectinload), bez N+1."""
    query = (
        select(UserModel)
        .where(*where)
        .options(
            selectinload(UserModel.profile),
            selectinload(UserModel.login_data),
            selectinload(UserModel.roles).selectinload(RoleModel.permissions),
        )
        .order_by(UserModel.email)
    )

    async with async_session_maker() as session:
        users = await session.scalars(query)

    return [
        model_to_type(
            UserType,
            user,
            profile=profile_to_type(user.profile) if user.profile else None,
            login_data=model_to_type(UserLoginDataType, user.login_data) if user.login_data else None,
            roles=[role_to_type(role) for role in user.roles],
        )
        for user in users
    ]


async def get_user_type(user_id: uuid.UUID) -> UserType | None:
    users = await load_user_types(UserModel.id == user_id)
    return users[0] if users else None


@strawberry.type
class UserQuery:
    @strawberry.field
    async def me(self, info: Info) -> UserType | None:
        current_user = info.context["user"]
        if current_user is None:
            return None
        return await get_user_type(current_user.id)

    @strawberry.field
    async def user(self, info: Info, id: uuid.UUID) -> UserType | None:
        if info.context["user"] is None:
            raise PermissionError("Not authenticated")
        return await get_user_type(id)

    @strawberry.field
    async def user_by_email(self, info: Info, email: str) -> UserType | None:
        """Dla superusera: znajduje konto, któremu chce nadać lub odebrać rolę (assignRole / removeRole)."""
        require_superuser(info)

        async with async_session_maker() as session:
            user = await SQLAlchemyUserDatabase(session, UserModel).get_by_email(email.strip())
        return await get_user_type(user.id) if user else None
