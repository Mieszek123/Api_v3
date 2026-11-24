import strawberry
import uuid

from sqlalchemy import select
from strawberry.types import Info

from app.access import get_owned
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.sorting import PrintingJobSort, SortDirection, order_by
from app.gql.types import PrintingJobType, model_to_type
from app.models import Exam as ExamModel, PrintingJob as PrintingJobModel


@strawberry.type
class PrintingQuery:
    @strawberry.field
    async def exam_printing_jobs(
        self, info: Info, exam_id: uuid.UUID, sort_by: PrintingJobSort = PrintingJobSort.CREATED_AT, direction: SortDirection = SortDirection.DESC
    ) -> list[PrintingJobType]:
        current_user = require_user(info)

        query = (
            select(PrintingJobModel)
            .where(PrintingJobModel.exam_id == exam_id)
            .order_by(*order_by(PrintingJobModel, sort_by, direction))
        )

        async with async_session_maker() as session:
            await get_owned(session, ExamModel, exam_id, current_user)
            jobs = await session.scalars(query)

        return [model_to_type(PrintingJobType, job) for job in jobs]

    @strawberry.field
    async def printing_job(self, info: Info, id: uuid.UUID) -> PrintingJobType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            job = await get_owned(session, PrintingJobModel, id, current_user)

        return model_to_type(PrintingJobType, job)
