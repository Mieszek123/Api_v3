import strawberry

from sqlalchemy import func, select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import require_superuser
from app.gql.types import LandingStatsType, ProgrammingLanguageType, TestimonialType, model_to_type
from app.models import (
    Course as CourseModel,
    Lesson as LessonModel,
    ProgrammingLanguage as ProgrammingLanguageModel,
    Question as QuestionModel,
    Testimonial as TestimonialModel,
)

MAX_TESTIMONIALS = 50


def count(query):
    return select(func.count()).select_from(query.subquery()).scalar_subquery()


# Strona główna: bez logowania (landingStats, testimonials, programmingLanguages).
@strawberry.type
class LandingQuery:
    @strawberry.field
    async def landing_stats(self) -> LandingStatsType:
        """Wszystkie 4 liczby jednym zapytaniem SQL."""
        public_courses = select(CourseModel.id).where(CourseModel.is_public.is_(True))
        query = select(
            count(select(ProgrammingLanguageModel.id)),
            count(public_courses),
            count(select(LessonModel.id).where(LessonModel.course_id.in_(public_courses))),
            count(select(QuestionModel.id).where(QuestionModel.is_archived.is_(False))),
        )

        async with async_session_maker() as session:
            languages, courses, lessons, tasks = (await session.execute(query)).one()

        return LandingStatsType(languages=languages, courses=courses, lessons=lessons, tasks=tasks)

    @strawberry.field
    async def testimonials(self, limit: int = 10) -> list[TestimonialType]:
        """Opublikowane opinie, najnowsze pierwsze (limit 1-50)."""
        limit = max(1, min(limit, MAX_TESTIMONIALS))
        query = (
            select(TestimonialModel)
            .where(TestimonialModel.is_published.is_(True))
            .order_by(TestimonialModel.created_at.desc(), TestimonialModel.id)
            .limit(limit)
        )

        async with async_session_maker() as session:
            testimonials = await session.scalars(query)

        return [model_to_type(TestimonialType, testimonial) for testimonial in testimonials]

    @strawberry.field
    async def programming_languages(self) -> list[ProgrammingLanguageType]:
        async with async_session_maker() as session:
            languages = await session.scalars(select(ProgrammingLanguageModel).order_by(ProgrammingLanguageModel.name))

        return [model_to_type(ProgrammingLanguageType, language) for language in languages]

    @strawberry.field
    async def all_testimonials(self, info: Info) -> list[TestimonialType]:
        """Panel admina: wszystkie opinie, także nieopublikowane."""
        require_superuser(info)

        async with async_session_maker() as session:
            testimonials = await session.scalars(select(TestimonialModel).order_by(TestimonialModel.created_at.desc()))

        return [model_to_type(TestimonialType, testimonial) for testimonial in testimonials]
