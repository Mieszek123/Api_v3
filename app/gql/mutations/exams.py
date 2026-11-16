import secrets
import strawberry
import uuid

from sqlalchemy import exists, select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import (
    commit_or_error,
    get_or_forbidden,
    get_owned,
    require_aware,
    require_min,
    require_user,
)
from app.gql.types import (
    ExamAccessCodeInput,
    ExamAccessCodeType,
    ExamCreateInput,
    ExamGroupInput,
    ExamGroupType,
    ExamPoolCreateInput,
    ExamPoolGroupType,
    ExamPoolGroupUpdateInput,
    ExamPoolType,
    ExamPoolUpdateInput,
    ExamQuestionType,
    ExamQuestionUpdateInput,
    ExamType,
    ExamUpdateInput,
    PoolQuestionType,
    apply_input,
    model_to_type,
)
from app.models import (
    Course as CourseModel,
    Exam as ExamModel,
    ExamAccessCode as ExamAccessCodeModel,
    ExamGroup as ExamGroupModel,
    ExamPool as ExamPoolModel,
    ExamPoolGroup as ExamPoolGroupModel,
    ExamQuestion as ExamQuestionModel,
    PoolQuestion as PoolQuestionModel,
    Question as QuestionModel,
    StudentGroup as StudentGroupModel,
)


# Łańcuch uprawnień: dziecko -> rodzic -> ... -> egzamin, którego creatorem musi być user.
async def owned_exam(session, exam_id, current_user):
    return await get_owned(session, ExamModel, exam_id, current_user, "creator_id")


async def owned_exam_child(session, model, obj_id, current_user):
    obj = await get_or_forbidden(session, model, obj_id)
    await owned_exam(session, obj.exam_id, current_user)
    return obj


async def owned_pool_group(session, group_id, current_user):
    group = await get_or_forbidden(session, ExamPoolGroupModel, group_id)
    await owned_exam_child(session, ExamPoolModel, group.pool_id, current_user)
    return group


async def check_course(session, course_id, current_user) -> None:
    """Egzamin można podpiąć tylko pod własny kurs (None = bez kursu)."""
    if course_id is not None:
        await get_owned(session, CourseModel, course_id, current_user, "creator_id")


async def check_question(session, question_id, current_user) -> None:
    await get_owned(session, QuestionModel, question_id, current_user, "creator_id")


@strawberry.type
class ExamMutation:
    #################
    # exam
    #################

    @strawberry.mutation
    async def create_exam(self, info: Info, data: ExamCreateInput) -> ExamType:
        current_user = require_user(info)
        require_min(data.time_limit_seconds, 1, "timeLimitSeconds")

        async with async_session_maker() as session:
            await check_course(session, data.course_id, current_user)
            exam = ExamModel(creator_id=current_user.id, **vars(data))
            session.add(exam)
            await commit_or_error(session, "Invalid exam data")
            await session.refresh(exam)

        return model_to_type(ExamType, exam)

    @strawberry.mutation
    async def update_exam(self, info: Info, id: uuid.UUID, data: ExamUpdateInput) -> ExamType:
        current_user = require_user(info)
        require_min(data.time_limit_seconds, 1, "timeLimitSeconds")

        async with async_session_maker() as session:
            exam = await owned_exam(session, id, current_user)
            if data.course_id is not strawberry.UNSET:
                await check_course(session, data.course_id, current_user)
            apply_input(exam, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(exam)

        return model_to_type(ExamType, exam)

    @strawberry.mutation
    async def delete_exam(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            exam = await owned_exam(session, id, current_user)
            await session.delete(exam)
            await session.commit()

        return True

    #################
    # exam questions
    #################

    @strawberry.mutation
    async def add_exam_question(
        self, info: Info, exam_id: uuid.UUID, question_id: uuid.UUID, position: int, is_mandatory: bool = False
    ) -> ExamQuestionType:
        current_user = require_user(info)
        require_min(position, 0, "position")

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            await check_question(session, question_id, current_user)
            duplicate = await session.scalar(
                select(
                    exists().where(
                        ExamQuestionModel.exam_id == exam_id, ExamQuestionModel.question_id == question_id
                    )
                )
            )
            if duplicate:
                raise ValueError("Question already in the exam")
            exam_question = ExamQuestionModel(
                exam_id=exam_id, question_id=question_id, position=position, is_mandatory=is_mandatory
            )
            session.add(exam_question)
            await commit_or_error(session, "Question already in the exam")
            await session.refresh(exam_question)

        return model_to_type(ExamQuestionType, exam_question)

    @strawberry.mutation
    async def update_exam_question(
        self, info: Info, id: uuid.UUID, data: ExamQuestionUpdateInput
    ) -> ExamQuestionType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            exam_question = await owned_exam_child(session, ExamQuestionModel, id, current_user)
            apply_input(exam_question, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(exam_question)

        return model_to_type(ExamQuestionType, exam_question)

    @strawberry.mutation
    async def remove_exam_question(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            exam_question = await owned_exam_child(session, ExamQuestionModel, id, current_user)
            await session.delete(exam_question)
            await session.commit()

        return True

    #################
    # exam <-> student group
    #################

    @strawberry.mutation
    async def assign_exam_group(
        self, info: Info, exam_id: uuid.UUID, group_id: uuid.UUID, data: ExamGroupInput
    ) -> ExamGroupType:
        """Przypisuje grupę do egzaminu; ponowne wywołanie zmienia okno dostępności."""
        current_user = require_user(info)
        require_aware(data.available_from, data.available_until)
        if data.available_from and data.available_until and data.available_from > data.available_until:
            raise ValueError("availableFrom must be before availableUntil")

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            await get_owned(session, StudentGroupModel, group_id, current_user)
            assignment = await session.get(ExamGroupModel, (exam_id, group_id))
            if assignment is None:
                assignment = ExamGroupModel(exam_id=exam_id, group_id=group_id)
                session.add(assignment)
            assignment.available_from = data.available_from
            assignment.available_until = data.available_until
            await commit_or_error(session, "Group already assigned, try again")
            await session.refresh(assignment)

        return model_to_type(ExamGroupType, assignment)

    @strawberry.mutation
    async def unassign_exam_group(self, info: Info, exam_id: uuid.UUID, group_id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            assignment = await session.get(ExamGroupModel, (exam_id, group_id))
            if assignment is None:
                return False
            await session.delete(assignment)
            await session.commit()

        return True

    #################
    # access codes
    #################

    @strawberry.mutation
    async def create_exam_access_code(
        self, info: Info, exam_id: uuid.UUID, data: ExamAccessCodeInput
    ) -> ExamAccessCodeType:
        current_user = require_user(info)
        require_min(data.max_uses, 1, "maxUses")
        require_aware(data.expires_at)

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            code = ExamAccessCodeModel(
                exam_id=exam_id,
                creator_id=current_user.id,
                exam_code=secrets.token_urlsafe(8),
                **vars(data),
            )
            session.add(code)
            await commit_or_error(session, "Code collision, try again")
            await session.refresh(code)

        return model_to_type(ExamAccessCodeType, code)

    @strawberry.mutation
    async def delete_exam_access_code(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            code = await owned_exam_child(session, ExamAccessCodeModel, id, current_user)
            await session.delete(code)
            await session.commit()

        return True

    #################
    # pools
    #################

    @strawberry.mutation
    async def create_exam_pool(self, info: Info, exam_id: uuid.UUID, data: ExamPoolCreateInput) -> ExamPoolType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            pool = ExamPoolModel(exam_id=exam_id, **vars(data))
            session.add(pool)
            await commit_or_error(session, "Invalid pool data")
            await session.refresh(pool)

        return model_to_type(ExamPoolType, pool)

    @strawberry.mutation
    async def update_exam_pool(self, info: Info, id: uuid.UUID, data: ExamPoolUpdateInput) -> ExamPoolType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            pool = await owned_exam_child(session, ExamPoolModel, id, current_user)
            apply_input(pool, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(pool)

        return model_to_type(ExamPoolType, pool)

    @strawberry.mutation
    async def delete_exam_pool(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            pool = await owned_exam_child(session, ExamPoolModel, id, current_user)
            await session.delete(pool)
            await session.commit()

        return True

    @strawberry.mutation
    async def create_exam_pool_group(
        self, info: Info, pool_id: uuid.UUID, group_name: str, pick_count: int
    ) -> ExamPoolGroupType:
        current_user = require_user(info)
        require_min(pick_count, 1, "pickCount")

        async with async_session_maker() as session:
            await owned_exam_child(session, ExamPoolModel, pool_id, current_user)
            group = ExamPoolGroupModel(pool_id=pool_id, group_name=group_name, pick_count=pick_count)
            session.add(group)
            await commit_or_error(session, "Invalid pool group data")
            await session.refresh(group)

        return model_to_type(ExamPoolGroupType, group)

    @strawberry.mutation
    async def update_exam_pool_group(
        self, info: Info, id: uuid.UUID, data: ExamPoolGroupUpdateInput
    ) -> ExamPoolGroupType:
        current_user = require_user(info)
        require_min(data.pick_count, 1, "pickCount")

        async with async_session_maker() as session:
            group = await owned_pool_group(session, id, current_user)
            apply_input(group, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(group)

        return model_to_type(ExamPoolGroupType, group)

    @strawberry.mutation
    async def delete_exam_pool_group(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            group = await owned_pool_group(session, id, current_user)
            await session.delete(group)
            await session.commit()

        return True

    @strawberry.mutation
    async def add_pool_question(
        self, info: Info, group_id: uuid.UUID, question_id: uuid.UUID, is_mandatory: bool = False
    ) -> PoolQuestionType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await owned_pool_group(session, group_id, current_user)
            await check_question(session, question_id, current_user)
            duplicate = await session.scalar(
                select(
                    exists().where(PoolQuestionModel.group_id == group_id, PoolQuestionModel.question_id == question_id)
                )
            )
            if duplicate:
                raise ValueError("Question already in the pool group")
            pool_question = PoolQuestionModel(group_id=group_id, question_id=question_id, is_mandatory=is_mandatory)
            session.add(pool_question)
            await commit_or_error(session, "Question already in the pool group")
            await session.refresh(pool_question)

        return model_to_type(PoolQuestionType, pool_question)

    @strawberry.mutation
    async def remove_pool_question(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            pool_question = await get_or_forbidden(session, PoolQuestionModel, id)
            await owned_pool_group(session, pool_question.group_id, current_user)
            await session.delete(pool_question)
            await session.commit()

        return True
