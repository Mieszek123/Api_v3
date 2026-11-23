import strawberry
import uuid

from sqlalchemy import delete
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import (
    STUDENT_GROUP_CREATE,
    commit_or_error,
    get_owned,
    require_permission,
    require_user,
)
from app.gql.types import (
    StudentGroupCreateInput,
    StudentGroupType,
    StudentGroupUpdateInput,
    apply_input,
    model_to_type,
)
from app.models import GroupStudent as GroupStudentModel, StudentGroup as StudentGroupModel


@strawberry.type
class StudentGroupMutation:
    @strawberry.mutation
    async def create_student_group(self, info: Info, data: StudentGroupCreateInput) -> StudentGroupType:
        current_user = require_user(info)

        group = StudentGroupModel(owner_id=current_user.id, name=data.name, description=data.description)

        async with async_session_maker() as session:
            await require_permission(session, current_user, STUDENT_GROUP_CREATE)
            session.add(group)
            await commit_or_error(session, "Group name already taken")
            await session.refresh(group)

        return model_to_type(StudentGroupType, group)

    @strawberry.mutation
    async def update_student_group(
        self, info: Info, id: uuid.UUID, data: StudentGroupUpdateInput
    ) -> StudentGroupType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            group = await get_owned(session, StudentGroupModel, id, current_user)
            apply_input(group, data)
            await commit_or_error(session, "Group name already taken or required field is empty")
            await session.refresh(group)

        return model_to_type(StudentGroupType, group)

    @strawberry.mutation
    async def delete_student_group(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            group = await get_owned(session, StudentGroupModel, id, current_user)
            await session.delete(group)
            await session.commit()

        return True

    @strawberry.mutation
    async def add_group_student(self, info: Info, group_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await get_owned(session, StudentGroupModel, group_id, current_user)
            session.add(GroupStudentModel(group_id=group_id, user_id=user_id))
            await commit_or_error(session, "User not found or already in the group")

        return True

    @strawberry.mutation
    async def remove_group_student(self, info: Info, group_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        current_user = require_user(info)

        query = delete(GroupStudentModel).where(
            GroupStudentModel.group_id == group_id,
            GroupStudentModel.user_id == user_id,
        )

        async with async_session_maker() as session:
            await get_owned(session, StudentGroupModel, group_id, current_user)
            result = await session.execute(query)
            await session.commit()

        return result.rowcount > 0
