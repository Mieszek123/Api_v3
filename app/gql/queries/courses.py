import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.access import check_org_access, owned_by, readable_course
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.sorting import CourseSort, SortDirection, order_by
from app.gql.types import CourseType, LessonType, model_to_type
from app.models import Course as CourseModel, Lesson as LessonModel


@strawberry.type
class CourseQuery:
    @strawberry.field
    async def my_courses(
        self, info: Info, sort_by: CourseSort = CourseSort.TITLE, direction: SortDirection = SortDirection.ASC
    ) -> list[CourseType]:
        """Kursy utworzone przez usera."""
        current_user = require_user(info)

        query = select(CourseModel).where(owned_by(CourseModel, current_user)).order_by(
            *order_by(CourseModel, sort_by, direction)
        )

        async with async_session_maker() as session:
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def organization_courses(
        self, info: Info, organization_id: uuid.UUID, sort_by: CourseSort = CourseSort.TITLE, direction: SortDirection = SortDirection.ASC
    ) -> list[CourseType]:
        """Wszystkie kursy organizacji; widzi je właściciel i członkowie."""
        current_user = require_user(info)

        query = (
            select(CourseModel)
            .where(CourseModel.organization_id == organization_id)
            .order_by(*order_by(CourseModel, sort_by, direction))
        )

        async with async_session_maker() as session:
            await check_org_access(session, organization_id, current_user)
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def public_courses(
        self, info: Info, sort_by: CourseSort = CourseSort.TITLE, direction: SortDirection = SortDirection.ASC
    ) -> list[CourseType]:
        require_user(info)

        query = select(CourseModel).where(CourseModel.is_public.is_(True)).order_by(
            *order_by(CourseModel, sort_by, direction)
        )

        async with async_session_maker() as session:
            courses = await session.scalars(query)

        return [model_to_type(CourseType, course) for course in courses]

    @strawberry.field
    async def course(self, info: Info, id: uuid.UUID) -> CourseType:
        """Kurs publiczny, własny albo z organizacji, do której user należy."""
        current_user = require_user(info)

        async with async_session_maker() as session:
            course = await readable_course(session, id, current_user)

        return model_to_type(CourseType, course)

    @strawberry.field
    async def course_lessons(self, info: Info, course_id: uuid.UUID) -> list[LessonType]:
        """Lekcje kursu w kolejności position; widzi je każdy, kto widzi kurs."""
        current_user = require_user(info)

        query = select(LessonModel).where(LessonModel.course_id == course_id).order_by(LessonModel.position)

        async with async_session_maker() as session:
            await readable_course(session, course_id, current_user)
            lessons = await session.scalars(query)

        return [model_to_type(LessonType, lesson) for lesson in lessons]
