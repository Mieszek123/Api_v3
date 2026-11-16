import strawberry
import uuid

from datetime import datetime


@strawberry.type
class OrganizationType:
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    type: str
    created_at: datetime
    updated_at: datetime


@strawberry.input
class OrganizationCreateInput:
    name: str
    type: str


@strawberry.input
class OrganizationUpdateInput:
    # UNSET = pole nie wysłane; null na kolumnie NOT NULL odrzuci baza
    name: str | None = strawberry.UNSET
    type: str | None = strawberry.UNSET
