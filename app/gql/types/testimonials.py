import strawberry
import uuid

from datetime import datetime


@strawberry.type
class TestimonialType:
    id: uuid.UUID
    rating: int
    title: str
    content: str
    author_name: str
    is_published: bool
    created_at: datetime


@strawberry.input
class TestimonialCreateInput:
    rating: int
    title: str
    content: str
    author_name: str
    is_published: bool = False


@strawberry.input
class TestimonialUpdateInput:
    rating: int | None = strawberry.UNSET
    title: str | None = strawberry.UNSET
    content: str | None = strawberry.UNSET
    author_name: str | None = strawberry.UNSET
    is_published: bool | None = strawberry.UNSET
