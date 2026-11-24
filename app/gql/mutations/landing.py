import strawberry
import uuid

from strawberry.types import Info

from app.access import get_or_forbidden
from app.db import async_session_maker
from app.gql.auth import require_superuser
from app.gql.mutations.crud import commit_or_error
from app.gql.types import (
    ProgrammingLanguageType,
    TestimonialCreateInput,
    TestimonialType,
    TestimonialUpdateInput,
    apply_input,
    model_to_type,
)
from app.models import ProgrammingLanguage as ProgrammingLanguageModel, Testimonial as TestimonialModel


def require_rating(rating) -> None:
    if rating is not None and rating is not strawberry.UNSET and not 1 <= rating <= 5:
        raise ValueError("rating must be between 1 and 5")


# Treść strony głównej: zarządza tylko superuser.
@strawberry.type
class LandingMutation:
    @strawberry.mutation
    async def create_programming_language(self, info: Info, name: str) -> ProgrammingLanguageType:
        require_superuser(info)

        language = ProgrammingLanguageModel(name=name)
        async with async_session_maker() as session:
            session.add(language)
            await commit_or_error(session, "Language already exists")
            await session.refresh(language)

        return model_to_type(ProgrammingLanguageType, language)

    @strawberry.mutation
    async def delete_programming_language(self, info: Info, id: int) -> bool:
        require_superuser(info)

        async with async_session_maker() as session:
            language = await get_or_forbidden(session, ProgrammingLanguageModel, id)
            await session.delete(language)
            await session.commit()

        return True

    @strawberry.mutation
    async def create_testimonial(self, info: Info, data: TestimonialCreateInput) -> TestimonialType:
        require_superuser(info)
        require_rating(data.rating)

        testimonial = TestimonialModel(**vars(data))
        async with async_session_maker() as session:
            session.add(testimonial)
            await commit_or_error(session, "Invalid testimonial data")
            await session.refresh(testimonial)

        return model_to_type(TestimonialType, testimonial)

    @strawberry.mutation
    async def update_testimonial(self, info: Info, id: uuid.UUID, data: TestimonialUpdateInput) -> TestimonialType:
        require_superuser(info)
        require_rating(data.rating)

        async with async_session_maker() as session:
            testimonial = await get_or_forbidden(session, TestimonialModel, id)
            apply_input(testimonial, data)
            await commit_or_error(session, "Invalid testimonial data")
            await session.refresh(testimonial)

        return model_to_type(TestimonialType, testimonial)

    @strawberry.mutation
    async def delete_testimonial(self, info: Info, id: uuid.UUID) -> bool:
        require_superuser(info)

        async with async_session_maker() as session:
            testimonial = await get_or_forbidden(session, TestimonialModel, id)
            await session.delete(testimonial)
            await session.commit()

        return True
