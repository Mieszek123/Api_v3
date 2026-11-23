from strawberry.tools import merge_types

from app.gql.mutations.landing import LandingMutation
from app.gql.mutations.courses import CourseMutation
from app.gql.mutations.exams import ExamMutation
from app.gql.mutations.groups import StudentGroupMutation
from app.gql.mutations.organizations import OrganizationMutation
from app.gql.mutations.printing import PrintingMutation
from app.gql.mutations.profile import ProfileMutation
from app.gql.mutations.questions import QuestionMutation
from app.gql.mutations.roles import RolesMutation

Mutation = merge_types(
    "Mutation",
    (
        ProfileMutation,
        RolesMutation,
        OrganizationMutation,
        StudentGroupMutation,
        CourseMutation,
        QuestionMutation,
        ExamMutation,
        PrintingMutation,
        LandingMutation,
    ),
)
