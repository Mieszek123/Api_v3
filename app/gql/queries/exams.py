import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import get_owned, owned_exam, owned_exam_child, owned_pool_group, require_user
from app.gql.sorting import ExamSort, SortDirection, order_by
from app.gql.types import (
    AssignedExamType,
    ExamAccessCodeType,
    ExamGroupType,
    ExamInstanceType,
    ExamPoolGroupType,
    ExamPoolType,
    ExamQuestionType,
    ExamType,
    PoolQuestionType,
    model_to_type,
)
from app.models import (
    Course as CourseModel,
    Exam as ExamModel,
    ExamAccessCode as ExamAccessCodeModel,
    ExamGroup as ExamGroupModel,
    ExamInstance as ExamInstanceModel,
    ExamPool as ExamPoolModel,
    ExamPoolGroup as ExamPoolGroupModel,
    ExamQuestion as ExamQuestionModel,
    GroupStudent as GroupStudentModel,
    PoolQuestion as PoolQuestionModel,
)


async def list_for_exam(type_cls, model, exam_id, current_user, *order_by):
    """Dzieci egzaminu (exam_id) dla jego autora."""
    query = select(model).where(model.exam_id == exam_id).order_by(*order_by)

    async with async_session_maker() as session:
        await owned_exam(session, exam_id, current_user)
        rows = await session.scalars(query)

    return [model_to_type(type_cls, row) for row in rows]


@strawberry.type
class ExamQuery:
    #################
    # teacher side (autor egzaminu)
    #################

    @strawberry.field
    async def my_exams(self, info: Info, sort_by: ExamSort = ExamSort.CREATED_AT, direction: SortDirection = SortDirection.DESC) -> list[ExamType]:
        current_user = require_user(info)

        query = select(ExamModel).where(ExamModel.creator_id == current_user.id).order_by(
            *order_by(ExamModel, sort_by, direction)
        )

        async with async_session_maker() as session:
            exams = await session.scalars(query)

        return [model_to_type(ExamType, exam) for exam in exams]

    @strawberry.field
    async def course_exams(
        self, info: Info, course_id: uuid.UUID, sort_by: ExamSort = ExamSort.CREATED_AT, direction: SortDirection = SortDirection.DESC
    ) -> list[ExamType]:
        current_user = require_user(info)

        query = select(ExamModel).where(ExamModel.course_id == course_id).order_by(
            *order_by(ExamModel, sort_by, direction)
        )

        async with async_session_maker() as session:
            await get_owned(session, CourseModel, course_id, current_user, "creator_id")
            exams = await session.scalars(query)

        return [model_to_type(ExamType, exam) for exam in exams]

    @strawberry.field
    async def exam(self, info: Info, id: uuid.UUID) -> ExamType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            exam = await owned_exam(session, id, current_user)

        return model_to_type(ExamType, exam)

    @strawberry.field
    async def exam_questions(self, info: Info, exam_id: uuid.UUID) -> list[ExamQuestionType]:
        current_user = require_user(info)
        return await list_for_exam(ExamQuestionType, ExamQuestionModel, exam_id, current_user, ExamQuestionModel.position)

    @strawberry.field
    async def exam_groups(self, info: Info, exam_id: uuid.UUID) -> list[ExamGroupType]:
        current_user = require_user(info)
        return await list_for_exam(ExamGroupType, ExamGroupModel, exam_id, current_user, ExamGroupModel.assigned_at)

    @strawberry.field
    async def exam_access_codes(self, info: Info, exam_id: uuid.UUID) -> list[ExamAccessCodeType]:
        current_user = require_user(info)
        return await list_for_exam(
            ExamAccessCodeType, ExamAccessCodeModel, exam_id, current_user, ExamAccessCodeModel.created_at
        )

    @strawberry.field
    async def exam_pools(self, info: Info, exam_id: uuid.UUID) -> list[ExamPoolType]:
        current_user = require_user(info)
        return await list_for_exam(ExamPoolType, ExamPoolModel, exam_id, current_user, ExamPoolModel.created_at)

    @strawberry.field
    async def exam_instances(self, info: Info, exam_id: uuid.UUID) -> list[ExamInstanceType]:
        current_user = require_user(info)
        return await list_for_exam(
            ExamInstanceType, ExamInstanceModel, exam_id, current_user, ExamInstanceModel.started_at.desc()
        )

    @strawberry.field
    async def exam_pool_groups(self, info: Info, pool_id: uuid.UUID) -> list[ExamPoolGroupType]:
        current_user = require_user(info)

        query = (
            select(ExamPoolGroupModel)
            .where(ExamPoolGroupModel.pool_id == pool_id)
            .order_by(ExamPoolGroupModel.created_at)
        )

        async with async_session_maker() as session:
            await owned_exam_child(session, ExamPoolModel, pool_id, current_user)
            groups = await session.scalars(query)

        return [model_to_type(ExamPoolGroupType, group) for group in groups]

    @strawberry.field
    async def pool_questions(self, info: Info, group_id: uuid.UUID) -> list[PoolQuestionType]:
        current_user = require_user(info)

        query = (
            select(PoolQuestionModel)
            .where(PoolQuestionModel.group_id == group_id)
            .order_by(PoolQuestionModel.created_at)
        )

        async with async_session_maker() as session:
            await owned_pool_group(session, group_id, current_user)
            questions = await session.scalars(query)

        return [model_to_type(PoolQuestionType, question) for question in questions]

    #################
    # student side
    #################

    @strawberry.field
    async def my_assigned_exams(self, info: Info) -> list[AssignedExamType]:
        """Opublikowane egzaminy przypisane do grup, w których user jest studentem (wraz z oknem dostępności)."""
        current_user = require_user(info)

        query = (
            select(ExamModel, ExamGroupModel)
            .join(ExamGroupModel, ExamGroupModel.exam_id == ExamModel.id)
            .join(GroupStudentModel, GroupStudentModel.group_id == ExamGroupModel.group_id)
            .where(GroupStudentModel.user_id == current_user.id, ExamModel.is_published.is_(True))
            .order_by(ExamGroupModel.available_from.asc().nulls_first(), ExamModel.title)
        )

        async with async_session_maker() as session:
            rows = await session.execute(query)

        return [
            AssignedExamType(
                exam=model_to_type(ExamType, exam),
                group_id=assignment.group_id,
                available_from=assignment.available_from,
                available_until=assignment.available_until,
            )
            for exam, assignment in rows
        ]
