import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.mutations.exams import owned_exam
from app.gql.permissions import get_owned, require_user
from app.gql.types import PrintingJobType, model_to_type
from app.models import PrintingJob as PrintingJobModel


@strawberry.type
class PrintingQuery:
    @strawberry.field
    async def exam_printing_jobs(self, info: Info, exam_id: uuid.UUID) -> list[PrintingJobType]:
        current_user = require_user(info)

        query = (
            select(PrintingJobModel)
            .where(PrintingJobModel.exam_id == exam_id)
            .order_by(PrintingJobModel.created_at.desc())
        )

        async with async_session_maker() as session:
            await owned_exam(session, exam_id, current_user)
            jobs = await session.scalars(query)

        return [model_to_type(PrintingJobType, job) for job in jobs]

    @strawberry.field
    async def printing_job(self, info: Info, id: uuid.UUID) -> PrintingJobType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            job = await get_owned(session, PrintingJobModel, id, current_user, "creator_id")

        return model_to_type(PrintingJobType, job)
