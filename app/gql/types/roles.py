import strawberry

from app.gql.types.convert import model_to_type
from app.models import Role as RoleModel


@strawberry.type
class PermissionType:
    id: int
    name: str
    description: str | None


@strawberry.type
class RoleType:
    id: int
    name: str
    description: str | None
    permissions: list[PermissionType]


def role_to_type(role: RoleModel) -> RoleType:
    permissions = [model_to_type(PermissionType, permission) for permission in role.permissions]
    return model_to_type(RoleType, role, permissions=permissions)
