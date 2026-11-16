import strawberry
import uuid

from datetime import datetime


@strawberry.type
class ExamType:
    id: uuid.UUID
    creator_id: uuid.UUID
    course_id: uuid.UUID | None
    title: str
    description: str | None
    exam_mode: str
    time_limit_seconds: int | None
    allow_page_leave: bool
    allow_randomize: bool
    allow_print: bool
    is_published: bool
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamQuestionType:
    id: uuid.UUID
    exam_id: uuid.UUID
    question_id: uuid.UUID
    position: int
    is_mandatory: bool
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamGroupType:
    exam_id: uuid.UUID
    group_id: uuid.UUID
    available_from: datetime | None
    available_until: datetime | None
    assigned_at: datetime


@strawberry.type
class ExamAccessCodeType:
    id: uuid.UUID
    exam_id: uuid.UUID
    creator_id: uuid.UUID
    exam_code: str
    max_uses: int | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamPoolType:
    id: uuid.UUID
    exam_id: uuid.UUID
    name: str
    context: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


@strawberry.type
class ExamPoolGroupType:
    id: uuid.UUID
    pool_id: uuid.UUID
    group_name: str
    pick_count: int
    created_at: datetime
    updated_at: datetime


@strawberry.type
class PoolQuestionType:
    id: uuid.UUID
    group_id: uuid.UUID
    question_id: uuid.UUID
    is_mandatory: bool
    created_at: datetime
    updated_at: datetime


@strawberry.input
class ExamCreateInput:
    title: str
    exam_mode: str
    course_id: uuid.UUID | None = None
    description: str | None = None
    time_limit_seconds: int | None = None
    allow_page_leave: bool = False
    allow_randomize: bool = False
    allow_print: bool = False


@strawberry.input
class ExamUpdateInput:
    # course_id: null = odpięcie od kursu
    course_id: uuid.UUID | None = strawberry.UNSET
    title: str | None = strawberry.UNSET
    description: str | None = strawberry.UNSET
    exam_mode: str | None = strawberry.UNSET
    time_limit_seconds: int | None = strawberry.UNSET
    allow_page_leave: bool | None = strawberry.UNSET
    allow_randomize: bool | None = strawberry.UNSET
    allow_print: bool | None = strawberry.UNSET
    is_published: bool | None = strawberry.UNSET


@strawberry.input
class ExamQuestionUpdateInput:
    position: int | None = strawberry.UNSET
    is_mandatory: bool | None = strawberry.UNSET


@strawberry.input
class ExamGroupInput:
    available_from: datetime | None = None
    available_until: datetime | None = None


@strawberry.input
class ExamAccessCodeInput:
    max_uses: int | None = None
    expires_at: datetime | None = None


@strawberry.input
class ExamPoolCreateInput:
    name: str
    context: str | None = None
    description: str | None = None


@strawberry.input
class ExamPoolUpdateInput:
    name: str | None = strawberry.UNSET
    context: str | None = strawberry.UNSET
    description: str | None = strawberry.UNSET


@strawberry.input
class ExamPoolGroupUpdateInput:
    group_name: str | None = strawberry.UNSET
    pick_count: int | None = strawberry.UNSET


@strawberry.type
class AssignedExamType:
    """Egzamin widziany przez studenta: przez którą grupę i w jakim oknie jest dostępny."""

    exam: ExamType
    group_id: uuid.UUID
    available_from: datetime | None
    available_until: datetime | None
