import strawberry
import uuid

from datetime import datetime
from decimal import Decimal


@strawberry.type
class CourseType:
    id: uuid.UUID
    organization_id: uuid.UUID
    creator_id: uuid.UUID
    title: str
    description: str | None
    is_public: bool
    price: Decimal | None
    language_id: int | None
    created_at: datetime
    updated_at: datetime


@strawberry.input
class CourseCreateInput:
    organization_id: uuid.UUID
    title: str
    description: str | None = None
    is_public: bool = False
    price: Decimal | None = None
    language_id: int | None = None


@strawberry.input
class CourseUpdateInput:
    # organization_id celowo pominięte: kursu nie przenosi się między organizacjami
    title: str | None = strawberry.UNSET
    description: str | None = strawberry.UNSET
    is_public: bool | None = strawberry.UNSET
    price: Decimal | None = strawberry.UNSET
    language_id: int | None = strawberry.UNSET
