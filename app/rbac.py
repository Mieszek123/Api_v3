"""RBAC: nazwy uprawnień sprawdzanych w kodzie i sprawdzanie, czy user je ma.

Baza dostaje je z migracji. Migracje są zamrożone, więc zmiana tych stałych = nowa rewizja Alembic;
zgodność bazy z tym plikiem pilnuje test_migrations.py.
"""

from sqlalchemy import exists, select

from app.models import (
    Permission as PermissionModel,
    RolePermission as RolePermissionModel,
    UserRole as UserRoleModel,
)

# *.write = tworzenie, zmiana i usuwanie (reguły: app/access.py)
ORGANIZATION_WRITE = "organization.write"
COURSE_WRITE = "course.write"
EXAM_WRITE = "exam.write"
QUESTION_WRITE = "question.write"
STUDENT_GROUP_WRITE = "student_group.write"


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
