import pytest

from test.helpers import CREATE_GROUP, CREATE_ORG, gql, token_for, user_id

UPDATE_ORG = """
mutation($id: UUID!, $name: String) { updateOrganization(id: $id, data: {name: $name}) { name type } }
"""


#################
# organizations
#################

@pytest.mark.asyncio
async def test_create_and_update_organization(client):
    token = await token_for(client, "owner@test.com")
    org = (await gql(client, token, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    assert org["ownerId"] == await user_id(client, token)

    #update zmienia tylko wysłane pole, type zostaje
    updated = (await gql(client, token, UPDATE_ORG, id=org["id"], name="Liceum"))["data"]["updateOrganization"]
    assert updated == {"name": "Liceum", "type": "school"}

@pytest.mark.asyncio
async def test_duplicate_organization_name(client):
    token = await token_for(client, "owner@test.com")
    await gql(client, token, CREATE_ORG, name="Szkoła")
    response = await gql(client, token, CREATE_ORG, name="Szkoła")
    assert response["errors"][0]["message"] == "Organization name already taken"

@pytest.mark.asyncio
async def test_null_required_field_rejected(client):
    token = await token_for(client, "owner@test.com")
    org = (await gql(client, token, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    response = await gql(client, token, UPDATE_ORG, id=org["id"], name=None)
    assert "errors" in response

@pytest.mark.asyncio
async def test_stranger_cannot_modify_organization(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]

    response = await gql(client, stranger, UPDATE_ORG, id=org["id"], name="Hack")
    assert response["errors"][0]["message"] == "Not found or forbidden"
    response = await gql(client, stranger, "mutation($id: UUID!) { deleteOrganization(id: $id) }", id=org["id"])
    assert response["errors"][0]["message"] == "Not found or forbidden"

@pytest.mark.asyncio
async def test_organization_members(client):
    owner = await token_for(client, "owner@test.com")
    member = await token_for(client, "member@test.com")
    member_id = await user_id(client, member)
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]

    add = "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }"
    remove = "mutation($o: UUID!, $u: UUID!) { removeOrganizationMember(organizationId: $o, userId: $u) }"
    assert (await gql(client, owner, add, o=org["id"], u=member_id))["data"]["addOrganizationMember"] is True
    assert (await gql(client, owner, add, o=org["id"], u=member_id))["errors"][0]["message"] == "User not found or already a member"
    assert (await gql(client, owner, remove, o=org["id"], u=member_id))["data"]["removeOrganizationMember"] is True
    assert (await gql(client, owner, remove, o=org["id"], u=member_id))["data"]["removeOrganizationMember"] is False


#################
# student groups
#################

@pytest.mark.asyncio
async def test_student_group_lifecycle(client):
    owner = await token_for(client, "owner@test.com")
    student = await token_for(client, "student@test.com")
    student_id = await user_id(client, student)

    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    assert group["description"] is None

    add = "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }"
    assert (await gql(client, owner, add, g=group["id"], u=student_id))["data"]["addGroupStudent"] is True
    #student nie jest właścicielem grupy
    assert (await gql(client, student, add, g=group["id"], u=student_id))["errors"][0]["message"] == "Not found or forbidden"

    delete = "mutation($id: UUID!) { deleteStudentGroup(id: $id) }"
    assert (await gql(client, owner, delete, id=group["id"]))["data"]["deleteStudentGroup"] is True
    assert (await gql(client, owner, delete, id=group["id"]))["errors"][0]["message"] == "Not found or forbidden"

@pytest.mark.asyncio
async def test_not_authenticated(client):
    response = await client.post("/graphql", json={"query": 'mutation { createStudentGroup(data: {name: "x"}) { id } }'})
    assert response.json()["errors"][0]["message"] == "Not authenticated"
