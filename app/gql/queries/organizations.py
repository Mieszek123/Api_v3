import strawberry
import uuid

from sqlalchemy import or_, select
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import check_org_access, require_user
from app.gql.queries.user import load_user_types
from app.gql.sorting import OrganizationSort, SortDirection, order_by
from app.gql.types import OrganizationType, UserType, model_to_type
from app.models import (
    Organization as OrganizationModel,
    OrganizationMember as OrganizationMemberModel,
    User as UserModel,
)


@strawberry.type
class OrganizationQuery:
    @strawberry.field
    async def my_organizations(
        self, info: Info, sort_by: OrganizationSort = OrganizationSort.NAME, direction: SortDirection = SortDirection.ASC
    ) -> list[OrganizationType]:
        """Organizacje, które user posiada albo do których należy."""
        current_user = require_user(info)

        member_of = select(OrganizationMemberModel.organization_id).where(
            OrganizationMemberModel.user_id == current_user.id
        )
        query = (
            select(OrganizationModel)
            .where(or_(OrganizationModel.owner_id == current_user.id, OrganizationModel.id.in_(member_of)))
            .order_by(*order_by(OrganizationModel, sort_by, direction))
        )

        async with async_session_maker() as session:
            organizations = await session.scalars(query)

        return [model_to_type(OrganizationType, organization) for organization in organizations]

    @strawberry.field
    async def organization(self, info: Info, id: uuid.UUID) -> OrganizationType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            organization = await check_org_access(session, id, current_user)

        return model_to_type(OrganizationType, organization)

    @strawberry.field
    async def organization_members(self, info: Info, organization_id: uuid.UUID) -> list[UserType]:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await check_org_access(session, organization_id, current_user)

        member_ids = select(OrganizationMemberModel.user_id).where(
            OrganizationMemberModel.organization_id == organization_id
        )
        return await load_user_types(UserModel.id.in_(member_ids))
