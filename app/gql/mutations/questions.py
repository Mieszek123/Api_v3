import strawberry
import uuid

from sqlalchemy import exists, select
from strawberry.types import Info

from app.access import get_manageable, require_create
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.mutations.crud import commit_or_error, delete_resource, update_resource
from app.gql.types import (
    QuestionCreateInput,
    QuestionMediaCreateInput,
    QuestionMediaType,
    QuestionOptionCreateInput,
    QuestionOptionType,
    QuestionOptionUpdateInput,
    QuestionType,
    QuestionUpdateInput,
    model_to_type,
)
from app.gql.validation import require_min
from app.models import (
    ExamInstanceQuestion as ExamInstanceQuestionModel,
    Question as QuestionModel,
    QuestionMedia as QuestionMediaModel,
    QuestionOption as QuestionOptionModel,
)


@strawberry.type
class QuestionMutation:
    @strawberry.mutation
    async def create_question(self, info: Info, data: QuestionCreateInput) -> QuestionType:
        current_user = require_user(info)
        require_min(data.max_score, 0, "maxScore")

        question = QuestionModel(creator_id=current_user.id, **vars(data))

        async with async_session_maker() as session:
            await require_create(session, current_user, QuestionModel)
            session.add(question)
            await commit_or_error(session, "Invalid question data")
            await session.refresh(question)

        return model_to_type(QuestionType, question)

    @strawberry.mutation
    async def update_question(self, info: Info, id: uuid.UUID, data: QuestionUpdateInput) -> QuestionType:
        current_user = require_user(info)
        require_min(data.max_score, 0, "maxScore")

        return await update_resource(current_user, QuestionModel, id, data, QuestionType, "Required field is empty")

    @strawberry.mutation
    async def delete_question(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            question = await get_manageable(session, QuestionModel, id, current_user)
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
            await get_manageable(session, QuestionModel, question_id, current_user)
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

        return await update_resource(current_user, QuestionOptionModel, id, data, QuestionOptionType, "Required field is empty")

    @strawberry.mutation
    async def delete_question_option(self, info: Info, id: uuid.UUID) -> bool:
        return await delete_resource(require_user(info), QuestionOptionModel, id)

    @strawberry.mutation
    async def add_question_media(
        self, info: Info, question_id: uuid.UUID, data: QuestionMediaCreateInput
    ) -> QuestionMediaType:
        current_user = require_user(info)
        require_min(data.position, 0, "position")

        async with async_session_maker() as session:
            await get_manageable(session, QuestionModel, question_id, current_user)
            media = QuestionMediaModel(question_id=question_id, **vars(data))
            session.add(media)
            await commit_or_error(session, "Invalid media data")
            await session.refresh(media)

        return model_to_type(QuestionMediaType, media)

    @strawberry.mutation
    async def delete_question_media(self, info: Info, id: uuid.UUID) -> bool:
        return await delete_resource(require_user(info), QuestionMediaModel, id)
