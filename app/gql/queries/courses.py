import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.mutations.courses import check_org_access
from app.gql.permissions import require_user
from app.gql.types import CourseType, model_to_type
from app.models import Course as CourseModel


@strawberry.type
class CourseQuery:
    @strawberry.field
    async def my_courses(self, info: Info) -> list[CourseType]:
        """Kursy utworzone przez usera."""
        current_user = require_user(info)

        query = select(CourseModel).where(CourseModel.creator_id == current_user.id).order_by(CourseModel.title)

        async with async_session_maker() as session:
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def organization_courses(self, info: Info, organization_id: uuid.UUID) -> list[CourseType]:
        """Wszystkie kursy organizacji; widzi je właściciel i członkowie."""
        current_user = require_user(info)

        query = (
            select(CourseModel)
            .where(CourseModel.organization_id == organization_id)
            .order_by(CourseModel.title)
        )

        async with async_session_maker() as session:
            await check_org_access(session, organization_id, current_user)
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def public_courses(self, info: Info) -> list[CourseType]:
        require_user(info)

        query = select(CourseModel).where(CourseModel.is_public.is_(True)).order_by(CourseModel.title)

        async with async_session_maker() as session:
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def course(self, info: Info, id: uuid.UUID) -> CourseType:
        """Kurs publiczny, własny albo z organizacji, do której user należy."""
        current_user = require_user(info)

        async with async_session_maker() as session:
            course = await session.get(CourseModel, id)
            if course is None:
                raise PermissionError("Not found or forbidden")
            if not (course.is_public or course.creator_id == current_user.id):
                await check_org_access(session, course.organization_id, current_user)

        return model_to_type(CourseType, course)
