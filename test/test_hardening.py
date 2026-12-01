"""Sortowanie list, limity zapytań GraphQL, izolacja klucza odpowiedzi, sprzątanie refresh tokenów."""

import pytest

from sqlalchemy import func, select, update

from app.models import RefreshToken
from test.conftest import TestSessionLocal
from test.helpers import CREATE_GROUP, gql, make_superuser, token_for, user_id


def names(response, field, key="name"):
    assert "errors" not in response, response
    return [row[key] for row in response["data"][field]]


@pytest.mark.asyncio
async def test_sorting(client):
    owner = await token_for(client, "owner@test.com")
    for name in ["B", "A", "C"]:
        await gql(client, owner, CREATE_GROUP, name=name)

    assert names(await gql(client, owner, "{ myStudentGroups { name } }"), "myStudentGroups") == ["A", "B", "C"]
    desc = await gql(client, owner, "{ myStudentGroups(sortBy: NAME, direction: DESC) { name } }")
    assert names(desc, "myStudentGroups") == ["C", "B", "A"]
    by_created = await gql(client, owner, "{ myStudentGroups(sortBy: CREATED_AT, direction: ASC) { name } }")
    assert names(by_created, "myStudentGroups") == ["B", "A", "C"]

    create = 'mutation($s: Decimal!) { createQuestion(data: {type: "single", questionText: "q", maxScore: $s}) { id } }'
    for score in ["3", "1", "2"]:
        await gql(client, owner, create, s=score)
    by_score = await gql(client, owner, "{ myQuestions(sortBy: MAX_SCORE, direction: ASC) { maxScore } }")
    assert names(by_score, "myQuestions", "maxScore") == ["1.00", "2.00", "3.00"]

    bad = await gql(client, owner, "{ myStudentGroups(sortBy: PASSWORD) { name } }")
    assert "errors" in bad  # tylko pola z enuma


@pytest.mark.asyncio
async def test_query_limits(client):
    owner = await token_for(client, "owner@test.com")
    aliases = "{ " + " ".join(f"a{i}: __typename" for i in range(31)) + " }"
    assert "31 aliases found" in (await gql(client, owner, aliases))["errors"][0]["message"]

    huge = "{ " + " ".join("__typename" for _ in range(3001)) + " }"
    assert "errors" in await gql(client, owner, huge)

    normal = await gql(client, owner, "{ me { roles { name permissions { name } } } }")
    assert "errors" not in normal


@pytest.mark.asyncio
async def test_student_cannot_read_answer_key(client):
    """Student przypisany do egzaminu nie dostaje opcji z is_correct żadną istniejącą ścieżką API."""
    teacher = await token_for(client, "teacher@test.com")
    student = await token_for(client, "student@test.com", teacher=False)

    question = (await gql(client, teacher, 'mutation { createQuestion(data: {type: "single", questionText: "2+2?", maxScore: "1"}) { id } }'))["data"]["createQuestion"]
    option = 'mutation($q: UUID!) { addQuestionOption(questionId: $q, data: {optionText: "4", position: 1, isCorrect: true}) { id } }'
    assert "errors" not in await gql(client, teacher, option, q=question["id"])
    exam = (await gql(client, teacher, 'mutation { createExam(data: {title: "E", examMode: "online"}) { id } }'))["data"]["createExam"]
    await gql(client, teacher, "mutation($e: UUID!, $q: UUID!) { addExamQuestion(examId: $e, questionId: $q, position: 1) { id } }", e=exam["id"], q=question["id"])
    await gql(client, teacher, 'mutation($id: UUID!) { updateExam(id: $id, data: {isPublished: true}) { id } }', id=exam["id"])
    group = (await gql(client, teacher, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    await gql(client, teacher, "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }", g=group["id"], u=await user_id(client, student))
    await gql(client, teacher, "mutation($e: UUID!, $g: UUID!) { assignExamGroup(examId: $e, groupId: $g, data: {}) { examId } }", e=exam["id"], g=group["id"])

    assigned = await gql(client, student, "{ myAssignedExams { exam { id } } }")
    assert assigned["data"]["myAssignedExams"] == [{"exam": {"id": exam["id"]}}]

    for query, variables in [
        ("query($q: UUID!) { questionOptions(questionId: $q) { isCorrect } }", {"q": question["id"]}),
        ("query($q: UUID!) { question(id: $q) { id } }", {"q": question["id"]}),
        ("query($e: UUID!) { examQuestions(examId: $e) { id } }", {"e": exam["id"]}),
        ("query($e: UUID!) { exam(id: $e) { id } }", {"e": exam["id"]}),
    ]:
        response = await gql(client, student, query, **variables)
        assert response["errors"][0]["message"] == "Not found or forbidden", query


@pytest.mark.asyncio
async def test_login_deletes_own_expired_refresh_tokens(client):
    await token_for(client, "a@test.com")
    await token_for(client, "b@test.com")
    async with TestSessionLocal() as session:
        await session.execute(update(RefreshToken).values(expires_at=func.now() - func.make_interval(0, 0, 0, 1)))
        await session.commit()

    await client.post("/auth/jwt/login", data={"username": "a@test.com", "password": "Str0ng-test-pass"})

    async with TestSessionLocal() as session:
        rows = (await session.execute(select(RefreshToken.expires_at > func.now()))).scalars().all()
    # a@: stary wygasły usunięty, został nowy; b@: jego wygasły zostaje (nie logował się)
    assert sorted(rows) == [False, True]


@pytest.mark.asyncio
async def test_admin_api_token(client, monkeypatch):
    from app.gql.schema import SERVICE_ADMIN_EMAIL

    me = "{ me { email } }"
    # bez zmiennej token nic nie daje
    assert (await gql(client, "admin-token", me))["data"]["me"] is None

    monkeypatch.setenv("ADMIN_API_TOKEN", "admin-token")
    # konto serwisowe jeszcze nie jest superuserem: token nie działa
    await token_for(client, SERVICE_ADMIN_EMAIL, teacher=False)
    assert (await gql(client, "admin-token", me))["data"]["me"] is None

    await make_superuser(client, SERVICE_ADMIN_EMAIL)
    assert (await gql(client, "admin-token", me))["data"]["me"] == {"email": SERVICE_ADMIN_EMAIL}
    assert (await gql(client, "wrong-token", me))["data"]["me"] is None
