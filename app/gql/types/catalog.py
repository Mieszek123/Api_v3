import strawberry
import uuid

from datetime import datetime


@strawberry.type
class ProgrammingLanguageType:
    id: int
    name: str


@strawberry.type
class LessonType:
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    content: str | None
    position: int
    created_at: datetime
    updated_at: datetime


@strawberry.input
class LessonCreateInput:
    title: str
    position: int
    content: str | None = None


@strawberry.input
class LessonUpdateInput:
    title: str | None = strawberry.UNSET
    content: str | None = strawberry.UNSET
    position: int | None = strawberry.UNSET


@strawberry.type
class LandingStatsType:
    """Pasek liczb na stronie głównej."""

    languages: int
    courses: int  # publiczne kursy
    lessons: int  # lekcje w publicznych kursach
    tasks: int  # pytania (bez zarchiwizowanych)
