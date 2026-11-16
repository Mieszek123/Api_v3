import strawberry
import uuid

from datetime import datetime
from decimal import Decimal


@strawberry.type
class QuestionType:
    id: uuid.UUID
    creator_id: uuid.UUID
    type: str
    question_text: str
    max_score: Decimal
    meta: str | None
    create_mode: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


@strawberry.type
class QuestionOptionType:
    id: uuid.UUID
    question_id: uuid.UUID
    option_text: str
    position: int
    # uwaga: nie zwracać studentowi w trakcie egzaminu
    is_correct: bool
    created_at: datetime
    updated_at: datetime


@strawberry.type
class QuestionMediaType:
    id: uuid.UUID
    question_id: uuid.UUID
    media_url: str
    media_type: str
    alt_text: str | None
    position: int
    created_at: datetime


@strawberry.input
class QuestionCreateInput:
    type: str
    question_text: str
    max_score: Decimal
    meta: str | None = None
    create_mode: str | None = None


@strawberry.input
class QuestionUpdateInput:
    type: str | None = strawberry.UNSET
    question_text: str | None = strawberry.UNSET
    max_score: Decimal | None = strawberry.UNSET
    meta: str | None = strawberry.UNSET
    create_mode: str | None = strawberry.UNSET
    is_archived: bool | None = strawberry.UNSET


@strawberry.input
class QuestionOptionCreateInput:
    option_text: str
    position: int
    is_correct: bool = False


@strawberry.input
class QuestionOptionUpdateInput:
    option_text: str | None = strawberry.UNSET
    position: int | None = strawberry.UNSET
    is_correct: bool | None = strawberry.UNSET


@strawberry.input
class QuestionMediaCreateInput:
    media_url: str
    media_type: str
    position: int
    alt_text: str | None = None
