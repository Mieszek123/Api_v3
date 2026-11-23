"""Sortowanie list w queries: pole z enuma danego typu + kierunek, np. myCourses(sortBy: PRICE, direction: DESC)."""

from enum import Enum

import strawberry


@strawberry.enum
class SortDirection(Enum):
    ASC = "asc"
    DESC = "desc"


# wartości enumów = nazwy kolumn modelu
@strawberry.enum
class CourseSort(Enum):
    TITLE = "title"
    PRICE = "price"
    CREATED_AT = "created_at"


@strawberry.enum
class ExamSort(Enum):
    TITLE = "title"
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"


@strawberry.enum
class QuestionSort(Enum):
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    TYPE = "type"
    MAX_SCORE = "max_score"


@strawberry.enum
class StudentGroupSort(Enum):
    NAME = "name"
    CREATED_AT = "created_at"


@strawberry.enum
class OrganizationSort(Enum):
    NAME = "name"
    CREATED_AT = "created_at"


@strawberry.enum
class PrintingJobSort(Enum):
    CREATED_AT = "created_at"
    PRINT_STATUS = "print_status"


def order_by(model, sort: Enum, direction: SortDirection):
    """Argumenty do .order_by(): wybrana kolumna (NULL zawsze na końcu) + id, żeby przy równych wartościach
    kolejność była stała między zapytaniami."""
    column = getattr(model, sort.value)
    ordered = column.asc() if direction is SortDirection.ASC else column.desc()
    return ordered.nulls_last(), model.id
