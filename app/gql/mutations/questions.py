import strawberry
import uuid

from sqlalchemy import exists, select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import commit_or_error, get_or_forbidden, get_owned, require_min, require_user
from app.gql.types import (
    QuestionCreateInput,
    QuestionMediaCreateInput,
    QuestionMediaType,
    QuestionOptionCreateInput,
    QuestionOptionType,
    QuestionOptionUpdateInput,
    QuestionType,
    QuestionUpdateInput,
    apply_input,
    model_to_type,
)
from app.models import (
    ExamInstanceQuestion as ExamInstanceQuestionModel,
    Question as QuestionModel,
    QuestionMedia as QuestionMediaModel,
    QuestionOption as QuestionOptionModel,
)


async def owned_question(session, question_id, current_user):
    return await get_owned(session, QuestionModel, question_id, current_user, "creator_id")


async def owned_question_child(session, model, obj_id, current_user):
    """Opcja / media pytania: uprawnienia dziedziczone po pytaniu."""
    obj = await get_or_forbidden(session, model, obj_id)
    await owned_question(session, obj.question_id, current_user)
    return obj


@strawberry.type
class QuestionMutation:
    @strawberry.mutation
    async def create_question(self, info: Info, data: QuestionCreateInput) -> QuestionType:
        current_user = require_user(info)
        require_min(data.max_score, 0, "maxScore")

        question = QuestionModel(creator_id=current_user.id, **vars(data))

        async with async_session_maker() as session:
            session.add(question)
            await commit_or_error(session, "Invalid question data")
            await session.refresh(question)

        return model_to_type(QuestionType, question)

    @strawberry.mutation
    async def update_question(self, info: Info, id: uuid.UUID, data: QuestionUpdateInput) -> QuestionType:
        current_user = require_user(info)
        require_min(data.max_score, 0, "maxScore")

        async with async_session_maker() as session:
            question = await owned_question(session, id, current_user)
            apply_input(question, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(question)

        return model_to_type(QuestionType, question)

    @strawberry.mutation
    async def delete_question(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            question = await owned_question(session, id, current_user)
            # FK z exam_instance_questions ma CASCADE: usunięcie skasowałoby odpowiedzi studentów
            used = await session.scalar(
                select(exists().where(ExamInstanceQuestionModel.question_id == id))
            )
            if used:
                raise ValueError("Question was used in exam attempts, archive it instead")
            await session.delete(question)
            await session.commit()

        return True

    @strawberry.mutation
    async def add_question_option(
        self, info: Info, question_id: uuid.UUID, data: QuestionOptionCreateInput
    ) -> QuestionOptionType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            await owned_question(session, question_id, current_user)
            option = QuestionOptionModel(question_id=question_id, **vars(data))
            session.add(option)
            await commit_or_error(session, "Invalid option data")
            await session.refresh(option)

        return model_to_type(QuestionOptionType, option)

    @strawberry.mutation
    async def update_question_option(
        self, info: Info, id: uuid.UUID, data: QuestionOptionUpdateInput
    ) -> QuestionOptionType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            option = await owned_question_child(session, QuestionOptionModel, id, current_user)
            apply_input(option, data)
            await commit_or_error(session, "Required field is empty")
            await session.refresh(option)

        return model_to_type(QuestionOptionType, option)

    @strawberry.mutation
    async def delete_question_option(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            option = await owned_question_child(session, QuestionOptionModel, id, current_user)
            await session.delete(option)
            await session.commit()

        return True

    @strawberry.mutation
    async def add_question_media(
        self, info: Info, question_id: uuid.UUID, data: QuestionMediaCreateInput
    ) -> QuestionMediaType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            await owned_question(session, question_id, current_user)
            media = QuestionMediaModel(question_id=question_id, **vars(data))
            session.add(media)
            await commit_or_error(session, "Invalid media data")
            await session.refresh(media)

        return model_to_type(QuestionMediaType, media)

    @strawberry.mutation
    async def delete_question_media(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            media = await owned_question_child(session, QuestionMediaModel, id, current_user)
            await session.delete(media)
            await session.commit()

        return True
