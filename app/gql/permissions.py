from decimal import Decimal
from typing import Any

import strawberry

from sqlalchemy import exists, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from strawberry.permission import BasePermission
from strawberry.types import Info

from app.models import (
    Course as CourseModel,
    Exam as ExamModel,
    ExamPool as ExamPoolModel,
    ExamPoolGroup as ExamPoolGroupModel,
    Lesson as LessonModel,
    Organization as OrganizationModel,
    OrganizationMember as OrganizationMemberModel,
    Permission as PermissionModel,
    Question as QuestionModel,
    RolePermission as RolePermissionModel,
    UserRole as UserRoleModel,
)

# RBAC: nazwy uprawnień sprawdzanych w kodzie.
# Migracja c4f1a2b9d7e3_rbac_seed wpisuje je do bazy razem z rolą "teacher" (ma wszystkie poniższe).
ORGANIZATION_CREATE = "organization.create"
COURSE_CREATE = "course.create"
EXAM_CREATE = "exam.create"
QUESTION_CREATE = "question.create"
STUDENT_GROUP_CREATE = "student_group.create"
TEACHER_ROLE = "teacher"
TEACHER_PERMISSIONS = (ORGANIZATION_CREATE, COURSE_CREATE, EXAM_CREATE, QUESTION_CREATE, STUDENT_GROUP_CREATE)


def require_superuser(info: Info) -> None:
    current_user = info.context["user"]
    if current_user is None or not current_user.is_superuser:
        raise PermissionError("Forbidden")


class IsSelfOrSuperuser(BasePermission):
    """Pole widzi tylko właściciel konta albo superuser. source = obiekt UserType."""

    message = "Forbidden"

    def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        current_user = info.context["user"]
        if current_user is None:
            return False
        return current_user.is_superuser or current_user.id == source.id


async def require_permission(session, current_user, name: str) -> None:
    """User musi mieć rolę z uprawnieniem `name` (user_roles -> role_permissions -> permissions); superuser zawsze może."""
    if current_user.is_superuser:
        return
    granted = await session.scalar(
        select(
            exists().where(
                UserRoleModel.user_id == current_user.id,
                RolePermissionModel.role_id == UserRoleModel.role_id,
                PermissionModel.id == RolePermissionModel.permission_id,
                PermissionModel.name == name,
            )
        )
    )
    if not granted:
        raise PermissionError("Forbidden")


def require_user(info: Info):
    current_user = info.context["user"]
    if current_user is None:
        raise PermissionError("Not authenticated")
    return current_user


async def get_owned(session, model, obj_id, current_user, owner_attr="owner_id"):
    """Zwraca obiekt, jeśli current_user jest jego właścicielem (owner_attr) albo superuserem."""
    obj = await session.get(model, obj_id)
    # ten sam błąd dla nie ma i nie owner
    if obj is None or (getattr(obj, owner_attr) != current_user.id and not current_user.is_superuser):
        raise PermissionError("Not found or forbidden")
    return obj


async def get_or_forbidden(session, model, obj_id):
    """Obiekt bez własnego właściciela (dziecko); uprawnienia sprawdza się potem na rodzicu."""
    obj = await session.get(model, obj_id)
    if obj is None:
        raise PermissionError("Not found or forbidden")
    return obj


# --- reguły dostępu do konkretnych zasobów (używane przez mutations i queries) ---


async def check_org_access(session, organization_id, current_user):
    """Organizacja, jeśli user jest jej właścicielem, członkiem albo superuserem (dodawanie kursów, odczyt)."""
    organization = await session.get(OrganizationModel, organization_id)
    if organization is None:
        raise PermissionError("Not found or forbidden")
    if current_user.is_superuser or organization.owner_id == current_user.id:
        return organization
    if await session.get(OrganizationMemberModel, (organization_id, current_user.id)) is None:
        raise PermissionError("Not found or forbidden")
    return organization


# Łańcuch uprawnień: dziecko -> rodzic -> ... -> egzamin, którego creatorem musi być user.
async def owned_exam(session, exam_id, current_user):
    return await get_owned(session, ExamModel, exam_id, current_user, "creator_id")


async def owned_exam_child(session, model, obj_id, current_user):
    obj = await get_or_forbidden(session, model, obj_id)
    await owned_exam(session, obj.exam_id, current_user)
    return obj


async def owned_pool_group(session, group_id, current_user):
    group = await get_or_forbidden(session, ExamPoolGroupModel, group_id)
    await owned_exam_child(session, ExamPoolModel, group.pool_id, current_user)
    return group


async def check_course(session, course_id, current_user) -> None:
    """Egzamin można podpiąć tylko pod własny kurs (None = bez kursu)."""
    if course_id is not None:
        await get_owned(session, CourseModel, course_id, current_user, "creator_id")


async def check_question(session, question_id, current_user) -> None:
    await get_owned(session, QuestionModel, question_id, current_user, "creator_id")


async def owned_question(session, question_id, current_user):
    return await get_owned(session, QuestionModel, question_id, current_user, "creator_id")


async def owned_question_child(session, model, obj_id, current_user):
    """Opcja / media pytania: uprawnienia dziedziczone po pytaniu."""
    obj = await get_or_forbidden(session, model, obj_id)
    await owned_question(session, obj.question_id, current_user)
    return obj


async def readable_course(session, course_id, current_user):
    """Kurs do odczytu (z lekcjami): publiczny, własny albo z organizacji, do której user należy."""
    course = await session.get(CourseModel, course_id)
    if course is None:
        raise PermissionError("Not found or forbidden")
    if not (course.is_public or course.creator_id == current_user.id):
        await check_org_access(session, course.organization_id, current_user)
    return course


async def owned_lesson(session, lesson_id, current_user):
    """Lekcja: edytować może tylko twórca kursu (albo superuser)."""
    lesson = await get_or_forbidden(session, LessonModel, lesson_id)
    await get_owned(session, CourseModel, lesson.course_id, current_user, "creator_id")
    return lesson


async def commit_or_error(session, message: str) -> None:
    """Commit; błędy bazy zamienia na czytelne, bez SQL i parametrów w odpowiedzi.

    IntegrityError: unique, NOT NULL, FK. Pozostałe DBAPIError: za długi tekst, liczba poza zakresem kolumny.
    """
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ValueError(message)
    except DBAPIError:  # asyncpg zgłasza za długi tekst / overflow jako ogólny DBAPIError, nie DataError
        await session.rollback()
        raise ValueError("Value too long or out of range")


def require_min(value, minimum, name: str) -> None:
    """Walidacja dolnej granicy; None i UNSET (pole niewysłane / puste) pomija."""
    if value is None or value is strawberry.UNSET:
        return
    # Decimal("NaN") przy porównaniu rzuca InvalidOperation, a Postgres numeric przyjąłby NaN
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError(f"{name} must be a finite number")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def require_aware(*values) -> None:
    """Data bez strefy czasowej zapisałaby się w strefie serwera, więc ją odrzucamy."""
    for value in values:
        if value is not None and value is not strawberry.UNSET and value.tzinfo is None:
            raise ValueError("Datetime must include a timezone offset")
