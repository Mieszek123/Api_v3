import strawberry
import uuid

from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import commit_or_error, get_or_forbidden, get_owned, require_user
from app.gql.types import PrintingJobCreateInput, PrintingJobType, model_to_type
from app.models import (
    Exam as ExamModel,
    ExamInstance as ExamInstanceModel,
    PrintingJob as PrintingJobModel,
)


@strawberry.type
class PrintingMutation:
    @strawberry.mutation
    async def create_printing_job(self, info: Info, data: PrintingJobCreateInput) -> PrintingJobType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            exam = await get_owned(session, ExamModel, data.exam_id, current_user, "creator_id")
            if not exam.allow_print:
                raise ValueError("Printing is disabled for this exam")
            if data.exam_instance_id is not None:
                instance = await get_or_forbidden(session, ExamInstanceModel, data.exam_instance_id)
                # podejście musi należeć do tego samego egzaminu
                if instance.exam_id != exam.id:
                    raise PermissionError("Not found or forbidden")
            job = PrintingJobModel(creator_id=current_user.id, print_status="pending", **vars(data))
            session.add(job)
            await commit_or_error(session, "Invalid printing job data")
            await session.refresh(job)

        return model_to_type(PrintingJobType, job)

    @strawberry.mutation
    async def delete_printing_job(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            job = await get_owned(session, PrintingJobModel, id, current_user, "creator_id")
            await session.delete(job)
            await session.commit()

        return True
