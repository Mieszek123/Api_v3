import strawberry
import uuid

from datetime import datetime
from decimal import Decimal


@strawberry.type
class AnonymousParticipantType:
    id: uuid.UUID
    access_code_id: uuid.UUID
    display_name: str
    email: str | None
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamInstanceType:
    id: uuid.UUID
    exam_id: uuid.UUID
    user_id: uuid.UUID | None
    anonymous_participant_id: uuid.UUID | None
    started_at: datetime
    finished_at: datetime | None
    time_allowed_seconds: int | None
    status: str
    score: Decimal | None
    max_score: Decimal | None
    attempt_number: int
    random_seed: int | None
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamInstanceQuestionType:
    id: uuid.UUID
    exam_instance_id: uuid.UUID
    question_id: uuid.UUID
    position: int
    is_mandatory: bool
    origin: str
    created_at: datetime
    updated_at: datetime


@strawberry.type
class AnswerType:
    id: uuid.UUID
    exam_instance_question_id: uuid.UUID
    text_answer: str | None
    uploaded_file_url: str | None
    is_marked_correct: bool | None
    auto_score: Decimal | None
    manual_score: Decimal | None
    graded: bool
    graded_at: datetime | None
    graded_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
