from strawberry.tools import merge_types

from app.gql.queries.landing import LandingQuery
from app.gql.queries.courses import CourseQuery
from app.gql.queries.exams import ExamQuery
from app.gql.queries.groups import StudentGroupQuery
from app.gql.queries.organizations import OrganizationQuery
from app.gql.queries.printing import PrintingQuery
from app.gql.queries.questions import QuestionQuery
from app.gql.queries.roles import RolesQuery
from app.gql.queries.user import UserQuery

Query = merge_types(
    "Query",
    (
        UserQuery,
        RolesQuery,
        OrganizationQuery,
        StudentGroupQuery,
        CourseQuery,
        QuestionQuery,
        ExamQuery,
        PrintingQuery,
        LandingQuery,
    ),
)
