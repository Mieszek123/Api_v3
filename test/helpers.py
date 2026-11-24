"""Wspólne funkcje testów GraphQL: konta, role, zapytania."""

from sqlalchemy import select, update

from app.models import Role, User, UserRole
from test.conftest import TestSessionLocal

TEACHER_ROLE = "teacher"


async def token_for(client, email, teacher=True):
    """Rejestruje i loguje usera; domyślnie z rolą teacher (może tworzyć zasoby), teacher=False = zwykłe konto."""
    await client.post("/auth/register", json={"email": email, "password": "Str0ng-test-pass"})
    if teacher:
        async with TestSessionLocal() as session:
            user = await session.scalar(select(User).where(User.email == email))
            role = await session.scalar(select(Role).where(Role.name == TEACHER_ROLE))
            if await session.get(UserRole, (user.id, role.id)) is None:
                session.add(UserRole(user_id=user.id, role_id=role.id))
                await session.commit()
    response = await client.post("/auth/jwt/login", data={"username": email, "password": "Str0ng-test-pass"})
    return response.json()["access_token"]

async def gql(client, token, query, **variables):
    response = await client.post(
        "/graphql",
        json={"query": query, "variables": variables},
        headers={"Authorization": f"Bearer {token}"},
    )
    return response.json()

async def user_id(client, token):
    return (await gql(client, token, "{ me { id } }"))["data"]["me"]["id"]


CREATE_ORG = """
mutation($name: String!) { createOrganization(data: {name: $name, type: "school"}) { id name ownerId } }
"""
CREATE_GROUP = """
mutation($name: String!) { createStudentGroup(data: {name: $name}) { id name description } }
"""


async def make_superuser(client, email):
    token = await token_for(client, email, teacher=False)
    async with TestSessionLocal() as session:
        await session.execute(update(User).where(User.email == email).values(is_superuser=True))
        await session.commit()
    return token
