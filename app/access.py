"""Model dostępu do zasobów: właściciele, uprawnienia i wszystkie reguły odczytu / zapisu.

- create: uprawnienie z roli (require_create)
- update / delete, także dzieci zasobu: własność + to samo uprawnienie (get_manageable);
  odebranie roli od razu blokuje zapis
- odczyt i podpięcie własnego zasobu pod inny: sama własność (get_owned, owned_by)
- odczyt w ramach organizacji / publiczny: check_org_access, in_organization, readable_course
- superuser może wszystko (listy my* pokazują mu tylko jego zasoby)

Rolę nadaje superuser (userByEmail + assignRole); nowe konto startuje bez roli.
"""

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import InstrumentedAttribute

from app.models import (
    Course,
    Exam,
    ExamAccessCode,
    ExamPool,
    ExamPoolGroup,
    ExamQuestion,
    Lesson,
    Organization,
    OrganizationMember,
    PoolQuestion,
    PrintingJob,
    Question,
    QuestionMedia,
    QuestionOption,
    StudentGroup,
)
from app.rbac import (
    COURSE_WRITE,
    EXAM_WRITE,
    ORGANIZATION_WRITE,
    QUESTION_WRITE,
    STUDENT_GROUP_WRITE,
    require_permission,
)


@dataclass(frozen=True)
class Resource:
    owner: InstrumentedAttribute  # kolumna z id właściciela
    permission: str  # potrzebne do tworzenia i zmieniania zasobu oraz jego dzieci


RESOURCES = {
    Organization: Resource(Organization.owner_id, ORGANIZATION_WRITE),
    StudentGroup: Resource(StudentGroup.owner_id, STUDENT_GROUP_WRITE),
    Course: Resource(Course.creator_id, COURSE_WRITE),
    Exam: Resource(Exam.creator_id, EXAM_WRITE),
    Question: Resource(Question.creator_id, QUESTION_WRITE),
}

# dziecko -> rodzic; właściciela i uprawnienie dziedziczy po zasobie na końcu łańcucha
PARENTS = {
    Lesson: Course,
    ExamQuestion: Exam,
    ExamAccessCode: Exam,
    ExamPool: Exam,
    ExamPoolGroup: ExamPool,
    PoolQuestion: ExamPoolGroup,
    PrintingJob: Exam,
    QuestionOption: Question,
    QuestionMedia: Question,
}


def _parent_id_attr(model) -> str:
    """Nazwa kolumny z id rodzica: jedyny klucz obcy modelu do tabeli rodzica (więcej niż jeden = błąd)."""
    [foreign_key] = [fk for fk in model.__table__.foreign_keys if fk.column.table is PARENTS[model].__table__]
    return foreign_key.parent.name


# liczone przy imporcie, żeby zła para w PARENTS wywróciła start aplikacji, a nie zapytanie
PARENT_ID_ATTRS = {model: _parent_id_attr(model) for model in PARENTS}


async def get_or_forbidden(session, model, obj_id):
    """Obiekt bez sprawdzania właściciela; brak obiektu daje ten sam błąd co cudzy obiekt."""
    obj = await session.get(model, obj_id)
    if obj is None:
        raise PermissionError("Not found or forbidden")
    return obj


async def _owned_with_resource(session, model, obj_id, current_user):
    """(obiekt, Resource z końca łańcucha rodziców) po sprawdzeniu, że łańcuch należy do current_user."""
    obj = await get_or_forbidden(session, model, obj_id)
    if model in PARENTS:
        parent_id = getattr(obj, PARENT_ID_ATTRS[model])
        _, resource = await _owned_with_resource(session, PARENTS[model], parent_id, current_user)
        return obj, resource
    resource = RESOURCES[model]
    if getattr(obj, resource.owner.key) != current_user.id and not current_user.is_superuser:
        raise PermissionError("Not found or forbidden")
    return obj, resource


async def get_owned(session, model, obj_id, current_user):
    """Obiekt do odczytu lub podpięcia. Do zmiany / usunięcia służy get_manageable."""
    obj, _ = await _owned_with_resource(session, model, obj_id, current_user)
    return obj


async def get_manageable(session, model, obj_id, current_user):
    """Obiekt do zmiany / usunięcia. Najpierw własność, żeby obcy nie poznał po błędzie, że obiekt istnieje."""
    obj, resource = await _owned_with_resource(session, model, obj_id, current_user)
    await require_permission(session, current_user, resource.permission)
    return obj


async def require_create(session, current_user, model) -> None:
    await require_permission(session, current_user, RESOURCES[model].permission)


def owned_by(model, current_user):
    """Warunek SQL: zasoby, których właścicielem jest user (listy my*)."""
    return RESOURCES[model].owner == current_user.id


def in_organization(current_user):
    """Warunek SQL: organizacje, które user posiada albo do których należy."""
    member_of = select(OrganizationMember.organization_id).where(OrganizationMember.user_id == current_user.id)
    return or_(owned_by(Organization, current_user), Organization.id.in_(member_of))


async def check_org_access(session, organization_id, current_user):
    """Organizacja, jeśli user jest jej właścicielem, członkiem albo superuserem (dodawanie kursów, odczyt)."""
    query = select(Organization).where(Organization.id == organization_id)
    if not current_user.is_superuser:
        query = query.where(in_organization(current_user))
    organization = await session.scalar(query)
    if organization is None:
        raise PermissionError("Not found or forbidden")
    return organization


async def readable_course(session, course_id, current_user):
    """Kurs do odczytu (z lekcjami): publiczny, własny albo z organizacji, do której user należy."""
    course = await get_or_forbidden(session, Course, course_id)
    if not (course.is_public or course.creator_id == current_user.id):
        await check_org_access(session, course.organization_id, current_user)
    return course
