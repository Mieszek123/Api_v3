import strawberry
import uuid

from sqlalchemy import delete
from strawberry.types import Info

from app.access import get_manageable, require_create
from app.db import async_session_maker
from app.gql.auth import require_user
from app.gql.mutations.crud import commit_or_error, delete_resource, update_resource
from app.gql.types import (
    OrganizationCreateInput,
    OrganizationType,
    OrganizationUpdateInput,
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
            await require_create(session, current_user, OrganizationModel)
            session.add(organization)
            await commit_or_error(session, "Organization name already taken")
            await session.refresh(organization)

        return model_to_type(OrganizationType, organization)

    @strawberry.mutation
    async def update_organization(
        self, info: Info, id: uuid.UUID, data: OrganizationUpdateInput
    ) -> OrganizationType:
        current_user = require_user(info)

        return await update_resource(current_user, OrganizationModel, id, data, OrganizationType, "Organization name already taken or required field is empty")

    @strawberry.mutation
    async def delete_organization(self, info: Info, id: uuid.UUID) -> bool:
        return await delete_resource(require_user(info), OrganizationModel, id)

    @strawberry.mutation
    async def add_organization_member(self, info: Info, organization_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        current_user = require_user(info)

        async with async_session_maker() as session:
            await get_manageable(session, OrganizationModel, organization_id, current_user)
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
            await get_manageable(session, OrganizationModel, organization_id, current_user)
            result = await session.execute(query)
            await session.commit()

        return result.rowcount > 0
