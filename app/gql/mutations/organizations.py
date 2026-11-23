import strawberry
import uuid

from sqlalchemy import delete
from strawberry.types import Info

from app.db import async_session_maker
from app.gql.permissions import (
    ORGANIZATION_CREATE,
    commit_or_error,
    get_owned,
    require_permission,
    require_user,
)
from app.gql.types import (
    OrganizationCreateInput,
    OrganizationType,
    OrganizationUpdateInput,
    apply_input,
    model_to_type,
)
from app.models import Organization as OrganizationModel, OrganizationMember as OrganizationMemberModel


@strawberry.type
class OrganizationMutation:
    @strawberry.mutation
    async def create_organization(self, info: Info, data: OrganizationCreateInput) -> OrganizationType:
        current_user = require_user(info)

        organization = OrganizationModel(owner_id=current_user.id, name=data.name, type=data.type)

        async with async_session_maker() as session:
            await require_permission(session, current_user, ORGANIZATION_CREATE)
            session.add(organization)
            await commit_or_error(session, "Organization name already taken")
            await session.refresh(organization)

        return model_to_type(OrganizationType, organization)

    @strawberry.mutation
    async def update_organization(
        self, info: Info, id: uuid.UUID, data: OrganizationUpdateInput
    ) -> OrganizationType:
        current_user = require_user(info)

        async with async_session_maker() as session:
            organization = await get_owned(session, OrganizationModel, id, current_user)
            apply_input(organization, data)
            await commit_or_error(session, "Organization name already taken or required field is empty")
            await session.refresh(organization)

        return model_to_type(OrganizationType, organization)

    @strawberry.mutation
    async def delete_organization(self, info: Info, id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            organization = await get_owned(session, OrganizationModel, id, current_user)
            await session.delete(organization)
            await session.commit()

        return True

    @strawberry.mutation
    async def add_organization_member(self, info: Info, organization_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await get_owned(session, OrganizationModel, organization_id, current_user)
            session.add(OrganizationMemberModel(organization_id=organization_id, user_id=user_id))
            await commit_or_error(session, "User not found or already a member")

        return True

    @strawberry.mutation
    async def remove_organization_member(
        self, info: Info, organization_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        current_user = require_user(info)

        query = delete(OrganizationMemberModel).where(
            OrganizationMemberModel.organization_id == organization_id,
            OrganizationMemberModel.user_id == user_id,
        )

        async with async_session_maker() as session:
            await get_owned(session, OrganizationModel, organization_id, current_user)
            result = await session.execute(query)
            await session.commit()

        return result.rowcount > 0
