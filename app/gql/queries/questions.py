import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.access import get_owned, owned_by
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.sorting import QuestionSort, SortDirection, order_by
from app.gql.types import QuestionMediaType, QuestionOptionType, QuestionType, model_to_type
from app.models import (
    Question as QuestionModel,
    QuestionMedia as QuestionMediaModel,
    QuestionOption as QuestionOptionModel,
)


# Bank pytań widzi tylko autor: opcje zawierają is_correct.
@strawberry.type
class QuestionQuery:
    @strawberry.field
    async def my_questions(
        self,
        info: Info,
        include_archived: bool = False,
        sort_by: QuestionSort = QuestionSort.CREATED_AT,
        direction: SortDirection = SortDirection.DESC,
    ) -> list[QuestionType]:
        current_user = require_user(info)

        query = select(QuestionModel).where(owned_by(QuestionModel, current_user))
        if not include_archived:
            query = query.where(QuestionModel.is_archived.is_(False))
        query = query.order_by(*order_by(QuestionModel, sort_by, direction))

        async with async_session_maker() as session:
            questions = await session.scalars(query)

        return [model_to_type(QuestionType, question) for question in questions]

    @strawberry.field
    async def question(self, info: Info, id: uuid.UUID) -> QuestionType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            question = await get_owned(session, QuestionModel, id, current_user)

        return model_to_type(QuestionType, question)

    @strawberry.field
    async def question_options(self, info: Info, question_id: uuid.UUID) -> list[QuestionOptionType]:
        current_user = require_user(info)

        query = (
            select(QuestionOptionModel)
            .where(QuestionOptionModel.question_id == question_id)
            .order_by(QuestionOptionModel.position)
        )

        async with async_session_maker() as session:
            await get_owned(session, QuestionModel, question_id, current_user)
            options = await session.scalars(query)

        return [model_to_type(QuestionOptionType, option) for option in options]

    @strawberry.field
    async def question_media(self, info: Info, question_id: uuid.UUID) -> list[QuestionMediaType]:
        current_user = require_user(info)

        query = (
            select(QuestionMediaModel)
            .where(QuestionMediaModel.question_id == question_id)
            .order_by(QuestionMediaModel.position)
        )

        async with async_session_maker() as session:
            await get_owned(session, QuestionModel, question_id, current_user)
            media = await session.scalars(query)

        return [model_to_type(QuestionMediaType, item) for item in media]
