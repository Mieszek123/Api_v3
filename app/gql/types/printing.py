import strawberry
import uuid

from datetime import datetime


@strawberry.type
class PrintingJobType:
    id: uuid.UUID
    creator_id: uuid.UUID
    exam_id: uuid.UUID
    exam_instance_id: uuid.UUID | None
    job_type: str
    parameters: str | None
    result_url: str | None
    print_status: str
    created_at: datetime
    updated_at: datetime


@strawberry.input
class PrintingJobCreateInput:
    exam_id: uuid.UUID
    job_type: str
    # null = wydruk całego egzaminu
    exam_instance_id: uuid.UUID | None = None
    parameters: str | None = None
