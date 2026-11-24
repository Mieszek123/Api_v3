"""Model dostępu (app/access.py): każda mutacja ma bramkę, role nadaje i odbiera superuser."""

import pytest

from sqlalchemy import delete

from app.gql.schema import schema
from app.models import UserRole
from test.conftest import TestSessionLocal
from test.helpers import CREATE_GROUP, CREATE_ORG, TEACHER_ROLE, gql, make_superuser, token_for, user_id

# mutacje bez wymaganej roli: user zmienia tylko własny profil
NO_ROLE_NEEDED = {"updateProfile"}

ANY_ID = "00000000-0000-0000-0000-000000000000"


async def create_resources(client, token, member_id):
    """Po jednym zasobie każdego rodzaju; zwraca ich id jako zmienne do mutacji."""

    async def create(field, args):
        response = await gql(client, token, f"mutation {{ {field}({args}) {{ id }} }}")
        assert "errors" not in response, (field, response)
        return response["data"][field]["id"]

    ids = {"user": member_id}
    ids["org"] = await create("createOrganization", 'data: {name: "Szkoła", type: "school"}')
    ids["group"] = await create("createStudentGroup", 'data: {name: "1A"}')
    ids["course"] = await create("createCourse", f'data: {{organizationId: "{ids["org"]}", title: "K"}}')
    ids["lesson"] = await create("createLesson", f'courseId: "{ids["course"]}", data: {{title: "L", position: 0}}')
    question = 'data: {type: "s", questionText: "q", maxScore: "1"}'
    ids["question"] = await create("createQuestion", question)
    ids["free_question"] = await create("createQuestion", question)  # niepodpięte, do addExamQuestion / addPoolQuestion
    ids["option"] = await create("addQuestionOption", f'questionId: "{ids["question"]}", data: {{optionText: "4", position: 1, isCorrect: true}}')
    ids["media"] = await create("addQuestionMedia", f'questionId: "{ids["question"]}", data: {{mediaUrl: "https://x/i.png", mediaType: "image", position: 0}}')
    ids["exam"] = await create("createExam", 'data: {title: "E", examMode: "online", allowPrint: true}')
    ids["exam_question"] = await create("addExamQuestion", f'examId: "{ids["exam"]}", questionId: "{ids["question"]}", position: 0')
    ids["code"] = await create("createExamAccessCode", f'examId: "{ids["exam"]}", data: {{}}')
    ids["pool"] = await create("createExamPool", f'examId: "{ids["exam"]}", data: {{name: "P"}}')
    ids["pool_group"] = await create("createExamPoolGroup", f'poolId: "{ids["pool"]}", groupName: "G", pickCount: 1')
    ids["pool_question"] = await create("addPoolQuestion", f'groupId: "{ids["pool_group"]}", questionId: "{ids["question"]}"')
    ids["job"] = await create("createPrintingJob", f'data: {{examId: "{ids["exam"]}", jobType: "pdf"}}')
    return ids


# mutacja -> argumenty, z którymi właściciel z rolą by przeszedł; %(x)s = id z create_resources
CREATE_MUTATIONS = {
    "createOrganization": 'data: {name: "Nowa", type: "school"}',
    "createStudentGroup": 'data: {name: "2B"}',
    "createCourse": 'data: {organizationId: "%(org)s", title: "K2"}',
    "createQuestion": 'data: {type: "s", questionText: "q", maxScore: "1"}',
    "createExam": 'data: {title: "E2", examMode: "online"}',
}
OWNED_MUTATIONS = {
    "updateOrganization": 'id: "%(org)s", data: {name: "Liceum"}',
    "addOrganizationMember": 'organizationId: "%(org)s", userId: "%(user)s"',
    "removeOrganizationMember": 'organizationId: "%(org)s", userId: "%(user)s"',
    "updateStudentGroup": 'id: "%(group)s", data: {name: "3C"}',
    "addGroupStudent": 'groupId: "%(group)s", userId: "%(user)s"',
    "removeGroupStudent": 'groupId: "%(group)s", userId: "%(user)s"',
    "updateCourse": 'id: "%(course)s", data: {title: "X"}',
    "createLesson": 'courseId: "%(course)s", data: {title: "L2", position: 1}',
    "updateLesson": 'id: "%(lesson)s", data: {title: "X"}',
    "updateQuestion": 'id: "%(question)s", data: {questionText: "X"}',
    "addQuestionOption": 'questionId: "%(question)s", data: {optionText: "5", position: 2, isCorrect: false}',
    "updateQuestionOption": 'id: "%(option)s", data: {optionText: "X"}',
    "addQuestionMedia": 'questionId: "%(question)s", data: {mediaUrl: "https://x/j.png", mediaType: "image", position: 1}',
    "updateExam": 'id: "%(exam)s", data: {title: "X"}',
    "addExamQuestion": 'examId: "%(exam)s", questionId: "%(free_question)s", position: 1',
    "updateExamQuestion": 'id: "%(exam_question)s", data: {position: 2}',
    "assignExamGroup": 'examId: "%(exam)s", groupId: "%(group)s", data: {}',
    "unassignExamGroup": 'examId: "%(exam)s", groupId: "%(group)s"',
    "createExamAccessCode": 'examId: "%(exam)s", data: {}',
    "createExamPool": 'examId: "%(exam)s", data: {name: "P2"}',
    "updateExamPool": 'id: "%(pool)s", data: {name: "X"}',
    "createExamPoolGroup": 'poolId: "%(pool)s", groupName: "G2", pickCount: 1',
    "updateExamPoolGroup": 'id: "%(pool_group)s", data: {groupName: "X"}',
    "addPoolQuestion": 'groupId: "%(pool_group)s", questionId: "%(free_question)s"',
    "createPrintingJob": 'data: {examId: "%(exam)s", jobType: "pdf"}',
    # usuwanie od dzieci do rodziców: gdy bramka przepuści, kolejne mutacje mają jeszcze na czym działać
    "deletePrintingJob": 'id: "%(job)s"',
    "removePoolQuestion": 'id: "%(pool_question)s"',
    "deleteExamPoolGroup": 'id: "%(pool_group)s"',
    "deleteExamPool": 'id: "%(pool)s"',
    "deleteExamAccessCode": 'id: "%(code)s"',
    "removeExamQuestion": 'id: "%(exam_question)s"',
    "deleteExam": 'id: "%(exam)s"',
    "deleteQuestionMedia": 'id: "%(media)s"',
    "deleteQuestionOption": 'id: "%(option)s"',
    "deleteQuestion": 'id: "%(question)s"',
    "deleteLesson": 'id: "%(lesson)s"',
    "deleteCourse": 'id: "%(course)s"',
    "deleteStudentGroup": 'id: "%(group)s"',
    "deleteOrganization": 'id: "%(org)s"',
}
SUPERUSER_MUTATIONS = {
    "assignRole": 'userId: "%(user)s", roleId: 1',
    "removeRole": 'userId: "%(user)s", roleId: 1',
    "createProgrammingLanguage": 'name: "Python"',
    "deleteProgrammingLanguage": "id: 1",
    "createTestimonial": 'data: {rating: 5, title: "t", content: "c", authorName: "a"}',
    "updateTestimonial": f'id: "{ANY_ID}", data: {{title: "X"}}',
    "deleteTestimonial": f'id: "{ANY_ID}"',
}
MUTATIONS = {**CREATE_MUTATIONS, **OWNED_MUTATIONS, **SUPERUSER_MUTATIONS}


def mutation_fields():
    return schema._schema.mutation_type.fields


def test_every_mutation_is_covered():
    """Nowa mutacja musi trafić do którejś tabeli powyżej, inaczej nikt nie sprawdza jej bramki."""
    assert set(mutation_fields()) == set(MUTATIONS) | NO_ROLE_NEEDED


async def run(client, token, field, ids):
    selection = " { __typename }" if "Type" in str(mutation_fields()[field].type) else ""
    return await gql(client, token, f"mutation {{ {field}({MUTATIONS[field] % ids}){selection} }}")


def messages(response):
    return [error["message"] for error in response.get("errors", [])]


@pytest.mark.asyncio
async def test_mutation_gates(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")  # ma rolę, ale nie jest właścicielem
    ids = await create_resources(client, owner, await user_id(client, stranger))

    for field in OWNED_MUTATIONS:
        assert messages(await run(client, stranger, field, ids)) == ["Not found or forbidden"], field
    for field in SUPERUSER_MUTATIONS:
        assert messages(await run(client, stranger, field, ids)) == ["Forbidden"], field

    async with TestSessionLocal() as session:
        await session.execute(delete(UserRole))
        await session.commit()

    # właściciel bez roli: czyta, ale nic nie zapisuje
    for field in MUTATIONS:
        assert messages(await run(client, owner, field, ids)) == ["Forbidden"], field
    for query in ["exam(id: $id) { id }", "examPools(examId: $id) { id }", "examPrintingJobs(examId: $id) { id }"]:
        assert messages(await gql(client, owner, f"query($id: UUID!) {{ {query} }}", id=ids["exam"])) == [], query

    # obcy bez roli dostaje ten sam błąd co obcy z rolą, więc nie dowie się, że obiekt istnieje
    for field in OWNED_MUTATIONS:
        assert messages(await run(client, stranger, field, ids)) == ["Not found or forbidden"], field

    # te same argumenty z rolą przechodzą, czyli powyższe "Forbidden" to bramka, a nie złe dane
    await token_for(client, "owner@test.com")
    for field in {**CREATE_MUTATIONS, **OWNED_MUTATIONS}:
        assert messages(await run(client, owner, field, ids)) == [], field


@pytest.mark.asyncio
async def test_organization_access(client):
    """Właściciel, członek i superuser widzą organizację; obcy nie."""
    owner = await token_for(client, "owner@test.com")
    member = await token_for(client, "member@test.com", teacher=False)
    stranger = await token_for(client, "stranger@test.com")
    admin = await make_superuser(client, "admin@test.com")
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]["id"]
    add = "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }"
    await gql(client, owner, add, o=org, u=await user_id(client, member))

    query = "query($id: UUID!) { organization(id: $id) { id } }"
    for token in [owner, member, admin]:
        assert (await gql(client, token, query, id=org))["data"] == {"organization": {"id": org}}
    assert messages(await gql(client, stranger, query, id=org)) == ["Not found or forbidden"]
    assert messages(await gql(client, admin, query, id=ANY_ID)) == ["Not found or forbidden"]


@pytest.mark.asyncio
async def test_teacher_onboarding_by_email(client):
    """Superuser znajduje konto po mailu, nadaje teacher, a potem odbiera."""
    newcomer = await token_for(client, "new@test.com", teacher=False)
    admin = await make_superuser(client, "admin@test.com")
    find = "query($e: String!) { userByEmail(email: $e) { id email isVerified roles { name } } }"

    assert messages(await gql(client, newcomer, find, e="admin@test.com")) == ["Forbidden"]
    assert (await gql(client, admin, find, e="nobody@test.com"))["data"]["userByEmail"] is None
    found = (await gql(client, admin, find, e=" New@Test.com "))["data"]["userByEmail"]
    assert found["email"] == "new@test.com" and found["roles"] == []

    roles = (await gql(client, admin, "{ roles { id name } }"))["data"]["roles"]
    teacher_id = next(role["id"] for role in roles if role["name"] == TEACHER_ROLE)
    change = "mutation($u: UUID!, $r: Int!) {{ {}(userId: $u, roleId: $r) }}"
    assert messages(await gql(client, admin, change.format("assignRole"), u=found["id"], r=teacher_id)) == []
    assert messages(await gql(client, newcomer, CREATE_GROUP, name="1A")) == []
    assert messages(await gql(client, admin, change.format("removeRole"), u=found["id"], r=teacher_id)) == []
    assert messages(await gql(client, newcomer, CREATE_GROUP, name="1B")) == ["Forbidden"]


@pytest.mark.asyncio
async def test_rbac_create_requires_permission(client):
    """Bez roli z uprawnieniem nie da się tworzyć zasobów; rola teacher albo superuser to odblokowuje."""
    plain = await token_for(client, "plain@test.com", teacher=False)
    create_question = 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "1"}) { id } }'
    for query, variables in [
        (CREATE_ORG, {"name": "Szkoła"}),
        (CREATE_GROUP, {"name": "1A"}),
        (create_question, {}),
        ('mutation { createExam(data: {title: "e", examMode: "online"}) { id } }', {}),
    ]:
        response = await gql(client, plain, query, **variables)
        assert response["errors"][0]["message"] == "Forbidden", query

    await token_for(client, "plain@test.com")  # przypisuje teacher temu samemu kontu
    assert "errors" not in await gql(client, plain, create_question)

    admin = await make_superuser(client, "admin@test.com")
    assert "errors" not in await gql(client, admin, CREATE_ORG, name="Admin org")
