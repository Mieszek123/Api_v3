import strawberry
import uuid

from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import (
    COURSE_CREATE,
    check_org_access,
    commit_or_error,
    get_owned,
    owned_lesson,
    require_min,
    require_permission,
    require_user,
)
from app.gql.types import (
    CourseCreateInput,
    CourseType,
    CourseUpdateInput,
    LessonCreateInput,
    LessonType,
    LessonUpdateInput,
    apply_input,
    model_to_type,
)
from app.models import Course as CourseModel, Lesson as LessonModel


@strawberry.type
class CourseMutation:
    @strawberry.mutation
    async def create_course(self, info: Info, data: CourseCreateInput) -> CourseType:
        current_user = require_user(info)
        require_min(data.price, 0, "price")

        async with async_session_maker() as session:
            await require_permission(session, current_user, COURSE_CREATE)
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
            await commit_or_error(session, "Invalid course data")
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

    #################
    # lessons
    #################

    @strawberry.mutation
    async def create_lesson(self, info: Info, course_id: uuid.UUID, data: LessonCreateInput) -> LessonType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            await get_owned(session, CourseModel, course_id, current_user, "creator_id")
            lesson = LessonModel(course_id=course_id, **vars(data))
            session.add(lesson)
            await commit_or_error(session, "Invalid lesson data")
            await session.refresh(lesson)

        return model_to_type(LessonType, lesson)

    @strawberry.mutation
    async def update_lesson(self, info: Info, id: uuid.UUID, data: LessonUpdateInput) -> LessonType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            lesson = await owned_lesson(session, id, current_user)
            apply_input(lesson, data)
            await commit_or_error(session, "Invalid lesson data")
            await session.refresh(lesson)

        return model_to_type(LessonType, lesson)

    @strawberry.mutation
    async def delete_lesson(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            lesson = await owned_lesson(session, id, current_user)
            await session.delete(lesson)
            await session.commit()

        return True
