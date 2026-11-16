import strawberry
import uuid

from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import commit_or_error, get_owned, require_min, require_user
from app.gql.types import CourseCreateInput, CourseType, CourseUpdateInput, apply_input, model_to_type
from app.models import (
    Course as CourseModel,
    Organization as OrganizationModel,
    OrganizationMember as OrganizationMemberModel,
)


async def check_org_access(session, organization_id, current_user):
    """Organizacja, jeśli user jest jej właścicielem, członkiem albo superuserem (dodawanie kursów, odczyt)."""
    organization = await session.get(OrganizationModel, organization_id)
    if organization is None:
        raise PermissionError("Not found or forbidden")
    if current_user.is_superuser or organization.owner_id == current_user.id:
        return organization
    if await session.get(OrganizationMemberModel, (organization_id, current_user.id)) is None:
        raise PermissionError("Not found or forbidden")
    return organization


@strawberry.type
class CourseMutation:
    @strawberry.mutation
    async def create_course(self, info: Info, data: CourseCreateInput) -> CourseType:
        current_user = require_user(info)
        require_min(data.price, 0, "price")

        async with async_session_maker() as session:
            await check_org_access(session, data.organization_id, current_user)
            course = CourseModel(creator_id=current_user.id, **vars(data))
            session.add(course)
            await commit_or_error(session, "Invalid course data")
            await session.refresh(course)

        return model_to_type(CourseType, course)

    @strawberry.mutation
    async def update_course(self, info: Info, id: uuid.UUID, data: CourseUpdateInput) -> CourseType:
        current_user = require_user(info)
        require_min(data.price, 0, "price")

        async with async_session_maker() as session:
            course = await get_owned(session, CourseModel, id, current_user, "creator_id")
            apply_input(course, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(course)

        return model_to_type(CourseType, course)

    @strawberry.mutation
    async def delete_course(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            course = await get_owned(session, CourseModel, id, current_user, "creator_id")
            await session.delete(course)
            await session.commit()

        return True
