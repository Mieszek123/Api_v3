import strawberry
import uuid

from strawberry.types import Info

from app.access import check_org_access, get_manageable, require_create
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.mutations.crud import commit_or_error, delete_resource, update_resource
from app.gql.types import (
    CourseCreateInput,
    CourseType,
    CourseUpdateInput,
    LessonCreateInput,
    LessonType,
    LessonUpdateInput,
    model_to_type,
)
from app.gql.validation import require_min
from app.models import Course as CourseModel, Lesson as LessonModel


@strawberry.type
class CourseMutation:
    @strawberry.mutation
    async def create_course(self, info: Info, data: CourseCreateInput) -> CourseType:
        current_user = require_user(info)
        require_min(data.price, 0, "price")

        async with async_session_maker() as session:
            await require_create(session, current_user, CourseModel)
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

        return await update_resource(current_user, CourseModel, id, data, CourseType, "Invalid course data")

    @strawberry.mutation
    async def delete_course(self, info: Info, id: uuid.UUID) -> bool:
        return await delete_resource(require_user(info), CourseModel, id)

    #################
    # lessons
    #################

    @strawberry.mutation
    async def create_lesson(self, info: Info, course_id: uuid.UUID, data: LessonCreateInput) -> LessonType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            await get_manageable(session, CourseModel, course_id, current_user)
            lesson = LessonModel(course_id=course_id, **vars(data))
            session.add(lesson)
            await commit_or_error(session, "Invalid lesson data")
            await session.refresh(lesson)

        return model_to_type(LessonType, lesson)

    @strawberry.mutation
    async def update_lesson(self, info: Info, id: uuid.UUID, data: LessonUpdateInput) -> LessonType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        return await update_resource(current_user, LessonModel, id, data, LessonType, "Invalid lesson data")

    @strawberry.mutation
    async def delete_lesson(self, info: Info, id: uuid.UUID) -> bool:
        return await delete_resource(require_user(info), LessonModel, id)
