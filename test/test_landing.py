"""Strona główna: statystyki jednym query, opinie, języki; lekcje w kursach."""

import pytest

from sqlalchemy import update

from app.models import Question, User
from test.conftest import TestSessionLocal
from test.test_gql_organizations_groups import CREATE_ORG, gql, gql_test_db, token_for  # noqa: F401


async def admin_token(client):
    token = await token_for(client, "admin@test.com", teacher=False)
    async with TestSessionLocal() as session:
        await session.execute(update(User).where(User.email == "admin@test.com").values(is_superuser=True))
        await session.commit()
    return token


async def anonymous(client, query, **variables):
    return (await client.post("/graphql", json={"query": query, "variables": variables})).json()


def ok(response, field):
    assert "errors" not in response, response
    return response["data"][field]


STATS = "{ landingStats { languages courses lessons tasks } }"
CREATE_COURSE = """mutation($o: UUID!, $p: Boolean!, $l: Int) {
  createCourse(data: {organizationId: $o, title: "Kurs", isPublic: $p, languageId: $l}) { id languageId } }"""
CREATE_LESSON = """mutation($c: UUID!, $t: String!, $p: Int!) {
  createLesson(courseId: $c, data: {title: $t, position: $p}) { id title position } }"""


@pytest.mark.asyncio
async def test_landing_stats_counts_public_data_without_login(client):
    assert ok(await anonymous(client, STATS), "landingStats") == {"languages": 0, "courses": 0, "lessons": 0, "tasks": 0}

    admin = await admin_token(client)
    teacher = await token_for(client, "teacher@test.com")
    python = ok(await gql(client, admin, "mutation { createProgrammingLanguage(name: \"Python\") { id name } }"), "createProgrammingLanguage")
    ok(await gql(client, admin, "mutation { createProgrammingLanguage(name: \"SQL\") { id } }"), "createProgrammingLanguage")
    duplicate = await gql(client, admin, "mutation { createProgrammingLanguage(name: \"SQL\") { id } }")
    assert duplicate["errors"][0]["message"] == "Language already exists"

    org = ok(await gql(client, teacher, CREATE_ORG, name="Szkoła"), "createOrganization")
    public = ok(await gql(client, teacher, CREATE_COURSE, o=org["id"], p=True, l=python["id"]), "createCourse")
    assert public["languageId"] == python["id"]
    private = ok(await gql(client, teacher, CREATE_COURSE, o=org["id"], p=False, l=None), "createCourse")
    for course, n in [(public, 3), (private, 2)]:
        for i in range(n):
            ok(await gql(client, teacher, CREATE_LESSON, c=course["id"], t=f"L{i}", p=i), "createLesson")
    question = 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "1"}) { id } }'
    ids = [ok(await gql(client, teacher, question), "createQuestion")["id"] for _ in range(3)]
    async with TestSessionLocal() as session:
        await session.execute(update(Question).where(Question.id == ids[0]).values(is_archived=True))
        await session.commit()

    # liczymy tylko publiczne kursy i ich lekcje; pytania bez zarchiwizowanych
    assert ok(await anonymous(client, STATS), "landingStats") == {"languages": 2, "courses": 1, "lessons": 3, "tasks": 2}
    languages = ok(await anonymous(client, "{ programmingLanguages { name } }"), "programmingLanguages")
    assert languages == [{"name": "Python"}, {"name": "SQL"}]


@pytest.mark.asyncio
async def test_testimonials_admin_only_and_public_sees_published(client):
    admin = await admin_token(client)
    teacher = await token_for(client, "teacher@test.com")
    create = """mutation($r: Int!, $pub: Boolean!) { createTestimonial(data: {rating: $r, title: "Super",
      content: "Polecam", authorName: "Jan", isPublished: $pub}) { id rating isPublished } }"""

    assert (await gql(client, teacher, create, r=5, pub=True))["errors"][0]["message"] == "Forbidden"
    assert (await gql(client, admin, create, r=6, pub=True))["errors"][0]["message"] == "rating must be between 1 and 5"

    shown = ok(await gql(client, admin, create, r=5, pub=True), "createTestimonial")
    hidden = ok(await gql(client, admin, create, r=4, pub=False), "createTestimonial")

    public = ok(await anonymous(client, "{ testimonials { id title authorName rating } }"), "testimonials")
    assert [t["id"] for t in public] == [shown["id"]]
    assert len(ok(await gql(client, admin, "{ allTestimonials { id } }"), "allTestimonials")) == 2
    assert "errors" in await gql(client, teacher, "{ allTestimonials { id } }")

    publish = "mutation($id: UUID!) { updateTestimonial(id: $id, data: {isPublished: true}) { isPublished } }"
    assert ok(await gql(client, admin, publish, id=hidden["id"]), "updateTestimonial") == {"isPublished": True}
    assert len(ok(await anonymous(client, "{ testimonials(limit: 1) { id } }"), "testimonials")) == 1
    assert ok(await gql(client, admin, "mutation($id: UUID!) { deleteTestimonial(id: $id) }", id=shown["id"]), "deleteTestimonial")


@pytest.mark.asyncio
async def test_lessons_access(client):
    teacher = await token_for(client, "teacher@test.com")
    stranger = await token_for(client, "stranger@test.com")
    org = ok(await gql(client, teacher, CREATE_ORG, name="Szkoła"), "createOrganization")
    private = ok(await gql(client, teacher, CREATE_COURSE, o=org["id"], p=False, l=None), "createCourse")
    ok(await gql(client, teacher, CREATE_LESSON, c=private["id"], t="Druga", p=2), "createLesson")
    first = ok(await gql(client, teacher, CREATE_LESSON, c=private["id"], t="Pierwsza", p=1), "createLesson")

    lessons = "query($c: UUID!) { courseLessons(courseId: $c) { title } }"
    assert ok(await gql(client, teacher, lessons, c=private["id"]), "courseLessons") == [{"title": "Pierwsza"}, {"title": "Druga"}]
    assert (await gql(client, stranger, lessons, c=private["id"]))["errors"][0]["message"] == "Not found or forbidden"
    assert "errors" in await gql(client, stranger, CREATE_LESSON, c=private["id"], t="X", p=3)
    edit = "mutation($id: UUID!) { updateLesson(id: $id, data: {title: \"Hack\"}) { title } }"
    assert "errors" in await gql(client, stranger, edit, id=first["id"])
    assert ok(await gql(client, teacher, edit, id=first["id"]), "updateLesson") == {"title": "Hack"}

    await gql(client, teacher, "mutation($id: UUID!) { updateCourse(id: $id, data: {isPublic: true}) { id } }", id=private["id"])
    assert len(ok(await gql(client, stranger, lessons, c=private["id"]), "courseLessons")) == 2
    bad_language = await gql(client, teacher, CREATE_COURSE, o=org["id"], p=False, l=999)
    assert bad_language["errors"][0]["message"] == "Invalid course data"
