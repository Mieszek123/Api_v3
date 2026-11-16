import strawberry
import uuid

from datetime import datetime


@strawberry.type
class StudentGroupType:
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


@strawberry.input
class StudentGroupCreateInput:
    name: str
    description: str | None = None


@strawberry.input
class StudentGroupUpdateInput:
    # UNSET = pole nie wysłane; null na kolumnie NOT NULL odrzuci baza
    name: str | None = strawberry.UNSET
    description: str | None = strawberry.UNSET
