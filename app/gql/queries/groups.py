import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.access import get_owned, owned_by
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.queries.user import load_user_types
from app.gql.sorting import SortDirection, StudentGroupSort, order_by
from app.gql.types import StudentGroupType, UserType, model_to_type
from app.models import GroupStudent as GroupStudentModel, StudentGroup as StudentGroupModel, User as UserModel


@strawberry.type
class StudentGroupQuery:
    @strawberry.field
    async def my_student_groups(
        self, info: Info, sort_by: StudentGroupSort = StudentGroupSort.NAME, direction: SortDirection = SortDirection.ASC
    ) -> list[StudentGroupType]:
        """Grupy, które user prowadzi (jest właścicielem)."""
        current_user = require_user(info)

        query = (
            select(StudentGroupModel)
            .where(owned_by(StudentGroupModel, current_user))
            .order_by(*order_by(StudentGroupModel, sort_by, direction))
        )

        async with async_session_maker() as session:
            groups = await session.scalars(query)

        return [model_to_type(StudentGroupType, group) for group in groups]

    @strawberry.field
    async def joined_student_groups(
        self, info: Info, sort_by: StudentGroupSort = StudentGroupSort.NAME, direction: SortDirection = SortDirection.ASC
    ) -> list[StudentGroupType]:
        """Grupy, do których user należy jako student."""
        current_user = require_user(info)

        query = (
            select(StudentGroupModel)
            .join(GroupStudentModel, GroupStudentModel.group_id == StudentGroupModel.id)
            .where(GroupStudentModel.user_id == current_user.id)
            .order_by(*order_by(StudentGroupModel, sort_by, direction))
        )

        async with async_session_maker() as session:
            groups = await session.scalars(query)

        return [model_to_type(StudentGroupType, group) for group in groups]

    @strawberry.field
    async def student_group(self, info: Info, id: uuid.UUID) -> StudentGroupType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            group = await get_owned(session, StudentGroupModel, id, current_user)

        return model_to_type(StudentGroupType, group)

    @strawberry.field
    async def group_students(self, info: Info, group_id: uuid.UUID) -> list[UserType]:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await get_owned(session, StudentGroupModel, group_id, current_user)

        student_ids = select(GroupStudentModel.user_id).where(GroupStudentModel.group_id == group_id)
        return await load_user_types(UserModel.id.in_(student_ids))
