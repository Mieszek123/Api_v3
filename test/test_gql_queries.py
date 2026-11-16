import pytest

from test.test_gql_exams import CREATE_COURSE, CREATE_EXAM, CREATE_QUESTION
from test.test_gql_organizations_groups import CREATE_GROUP, CREATE_ORG, gql, gql_test_db, token_for, user_id  # noqa: F401

FORBIDDEN = "Not found or forbidden"


def error(response):
    return response["errors"][0]["message"]


async def setup_people(client):
    owner = await token_for(client, "owner@test.com")
    member = await token_for(client, "member@test.com")
    stranger = await token_for(client, "stranger@test.com")
    return owner, member, stranger


#################
# organizations
#################

@pytest.mark.asyncio
async def test_organization_queries(client):
    owner, member, stranger = await setup_people(client)
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    add = "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }"
    await gql(client, owner, add, o=org["id"], u=await user_id(client, member))

    mine = "{ myOrganizations { id name } }"
    assert [o["id"] for o in (await gql(client, owner, mine))["data"]["myOrganizations"]] == [org["id"]]
    #członek też widzi organizację, obcy nie
    assert [o["id"] for o in (await gql(client, member, mine))["data"]["myOrganizations"]] == [org["id"]]
    assert (await gql(client, stranger, mine))["data"]["myOrganizations"] == []

    one = "query($id: UUID!) { organization(id: $id) { name } }"
    assert (await gql(client, member, one, id=org["id"]))["data"]["organization"]["name"] == "Szkoła"
    assert error(await gql(client, stranger, one, id=org["id"])) == FORBIDDEN

    members = "query($id: UUID!) { organizationMembers(organizationId: $id) { id email profile { username } } }"
    result = (await gql(client, owner, members, id=org["id"]))["data"]["organizationMembers"]
    #email obcego usera jest prywatny
    assert result == [{"id": await user_id(client, member), "email": None, "profile": None}]
    assert error(await gql(client, stranger, members, id=org["id"])) == FORBIDDEN


#################
# student groups
#################

@pytest.mark.asyncio
async def test_student_group_queries(client):
    owner, student, stranger = await setup_people(client)
    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    student_id = await user_id(client, student)
    await gql(client, owner, "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }", g=group["id"], u=student_id)

    assert (await gql(client, owner, "{ myStudentGroups { name } }"))["data"]["myStudentGroups"] == [{"name": "1A"}]
    assert (await gql(client, student, "{ myStudentGroups { name } }"))["data"]["myStudentGroups"] == []
    assert (await gql(client, student, "{ joinedStudentGroups { name } }"))["data"]["joinedStudentGroups"] == [{"name": "1A"}]

    one = "query($id: UUID!) { studentGroup(id: $id) { name } }"
    assert (await gql(client, owner, one, id=group["id"]))["data"]["studentGroup"]["name"] == "1A"
    assert error(await gql(client, stranger, one, id=group["id"])) == FORBIDDEN

    students = "query($id: UUID!) { groupStudents(groupId: $id) { id } }"
    assert (await gql(client, owner, students, id=group["id"]))["data"]["groupStudents"] == [{"id": student_id}]
    #student nie widzi listy kolegów z grupy
    assert error(await gql(client, student, students, id=group["id"])) == FORBIDDEN


#################
# courses
#################

@pytest.mark.asyncio
async def test_course_queries(client):
    owner, member, stranger = await setup_people(client)
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    await gql(client, owner, "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }", o=org["id"], u=await user_id(client, member))
    course = (await gql(client, owner, CREATE_COURSE, org=org["id"]))["data"]["createCourse"]

    assert [c["id"] for c in (await gql(client, owner, "{ myCourses { id } }"))["data"]["myCourses"]] == [course["id"]]
    assert (await gql(client, member, "{ myCourses { id } }"))["data"]["myCourses"] == []

    in_org = "query($o: UUID!) { organizationCourses(organizationId: $o) { id } }"
    assert [c["id"] for c in (await gql(client, member, in_org, o=org["id"]))["data"]["organizationCourses"]] == [course["id"]]
    assert error(await gql(client, stranger, in_org, o=org["id"])) == FORBIDDEN

    one = "query($id: UUID!) { course(id: $id) { title isPublic } }"
    assert (await gql(client, member, one, id=course["id"]))["data"]["course"]["title"] == "Matma"
    assert error(await gql(client, stranger, one, id=course["id"])) == FORBIDDEN

    #po upublicznieniu kurs widzi każdy zalogowany
    assert (await gql(client, stranger, "{ publicCourses { id } }"))["data"]["publicCourses"] == []
    await gql(client, owner, "mutation($id: UUID!) { updateCourse(id: $id, data: {isPublic: true}) { id } }", id=course["id"])
    assert [c["id"] for c in (await gql(client, stranger, "{ publicCourses { id } }"))["data"]["publicCourses"]] == [course["id"]]
    assert (await gql(client, stranger, one, id=course["id"]))["data"]["course"]["isPublic"] is True


#################
# questions
#################

@pytest.mark.asyncio
async def test_question_queries(client):
    owner, _, stranger = await setup_people(client)
    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    archived = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    await gql(client, owner, "mutation($id: UUID!) { updateQuestion(id: $id, data: {isArchived: true}) { id } }", id=archived["id"])
    for position in (2, 1):
        await gql(client, owner, 'mutation($q: UUID!, $p: Int!) { addQuestionOption(questionId: $q, data: {optionText: "o", position: $p}) { id } }', q=question["id"], p=position)
    await gql(client, owner, 'mutation($q: UUID!) { addQuestionMedia(questionId: $q, data: {mediaUrl: "u", mediaType: "image", position: 0}) { id } }', q=question["id"])

    mine = "query($a: Boolean!) { myQuestions(includeArchived: $a) { id } }"
    assert [q["id"] for q in (await gql(client, owner, mine, a=False))["data"]["myQuestions"]] == [question["id"]]
    assert len((await gql(client, owner, mine, a=True))["data"]["myQuestions"]) == 2
    assert (await gql(client, stranger, mine, a=True))["data"]["myQuestions"] == []

    one = "query($id: UUID!) { question(id: $id) { questionText } }"
    assert (await gql(client, owner, one, id=question["id"]))["data"]["question"]["questionText"] == "2+2?"
    assert error(await gql(client, stranger, one, id=question["id"])) == FORBIDDEN

    options = "query($id: UUID!) { questionOptions(questionId: $id) { position isCorrect } }"
    assert [o["position"] for o in (await gql(client, owner, options, id=question["id"]))["data"]["questionOptions"]] == [1, 2]
    #obcy nie może podejrzeć poprawnych odpowiedzi
    assert error(await gql(client, stranger, options, id=question["id"])) == FORBIDDEN

    media = "query($id: UUID!) { questionMedia(questionId: $id) { mediaType } }"
    assert (await gql(client, owner, media, id=question["id"]))["data"]["questionMedia"] == [{"mediaType": "image"}]
    assert error(await gql(client, stranger, media, id=question["id"])) == FORBIDDEN


#################
# exams (autor)
#################

@pytest.mark.asyncio
async def test_exam_queries(client):
    owner, member, stranger = await setup_people(client)
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    course = (await gql(client, owner, CREATE_COURSE, org=org["id"]))["data"]["createCourse"]
    exam = (await gql(client, owner, CREATE_EXAM, course=course["id"]))["data"]["createExam"]
    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    e = exam["id"]

    await gql(client, owner, "mutation($e: UUID!, $q: UUID!) { addExamQuestion(examId: $e, questionId: $q, position: 1) { id } }", e=e, q=question["id"])
    await gql(client, owner, "mutation($e: UUID!, $g: UUID!) { assignExamGroup(examId: $e, groupId: $g, data: {}) { examId } }", e=e, g=group["id"])
    await gql(client, owner, "mutation($e: UUID!) { createExamAccessCode(examId: $e, data: {}) { id } }", e=e)
    pool = (await gql(client, owner, 'mutation($e: UUID!) { createExamPool(examId: $e, data: {name: "P"}) { id } }', e=e))["data"]["createExamPool"]
    pool_group = (await gql(client, owner, 'mutation($p: UUID!) { createExamPoolGroup(poolId: $p, groupName: "G", pickCount: 1) { id } }', p=pool["id"]))["data"]["createExamPoolGroup"]
    await gql(client, owner, "mutation($g: UUID!, $q: UUID!) { addPoolQuestion(groupId: $g, questionId: $q) { id } }", g=pool_group["id"], q=question["id"])

    assert [x["id"] for x in (await gql(client, owner, "{ myExams { id } }"))["data"]["myExams"]] == [e]
    assert (await gql(client, stranger, "{ myExams { id } }"))["data"]["myExams"] == []

    by_course = "query($c: UUID!) { courseExams(courseId: $c) { id } }"
    assert [x["id"] for x in (await gql(client, owner, by_course, c=course["id"]))["data"]["courseExams"]] == [e]
    assert error(await gql(client, stranger, by_course, c=course["id"])) == FORBIDDEN

    #każde query dziecka egzaminu: autor dostaje 1 wiersz, obcy błąd
    per_exam = {
        "exam": "query($id: UUID!) { exam(id: $id) { id } }",
        "examQuestions": "query($id: UUID!) { examQuestions(examId: $id) { questionId } }",
        "examGroups": "query($id: UUID!) { examGroups(examId: $id) { groupId } }",
        "examAccessCodes": "query($id: UUID!) { examAccessCodes(examId: $id) { examCode } }",
        "examPools": "query($id: UUID!) { examPools(examId: $id) { name } }",
        "examPoolGroups": "query($id: UUID!) { examPoolGroups(poolId: $id) { groupName } }",
        "poolQuestions": "query($id: UUID!) { poolQuestions(groupId: $id) { questionId } }",
        "examInstances": "query($id: UUID!) { examInstances(examId: $id) { id } }",
        "examPrintingJobs": "query($id: UUID!) { examPrintingJobs(examId: $id) { id } }",
    }
    ids = {"examPoolGroups": pool["id"], "poolQuestions": pool_group["id"]}
    for name, query in per_exam.items():
        target = ids.get(name, e)
        data = (await gql(client, owner, query, id=target))["data"][name]
        if name == "exam":
            assert data["id"] == e
        elif name in ("examInstances", "examPrintingJobs"):
            assert data == []
        else:
            assert len(data) == 1, name
        assert error(await gql(client, stranger, query, id=target)) == FORBIDDEN, name


#################
# student side + printing
#################

@pytest.mark.asyncio
async def test_my_assigned_exams(client):
    owner, student, stranger = await setup_people(client)
    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    await gql(client, owner, "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }", g=group["id"], u=await user_id(client, student))
    await gql(client, owner, 'mutation($e: UUID!, $g: UUID!) { assignExamGroup(examId: $e, groupId: $g, data: {availableFrom: "2026-01-01T10:00:00+00:00"}) { examId } }', e=exam["id"], g=group["id"])

    assigned = "{ myAssignedExams { exam { id title } groupId availableFrom } }"
    #nieopublikowany egzamin jest niewidoczny dla studenta
    assert (await gql(client, student, assigned))["data"]["myAssignedExams"] == []
    await gql(client, owner, "mutation($id: UUID!) { updateExam(id: $id, data: {isPublished: true}) { id } }", id=exam["id"])
    result = (await gql(client, student, assigned))["data"]["myAssignedExams"]
    assert len(result) == 1
    assert result[0]["exam"]["id"] == exam["id"] and result[0]["groupId"] == group["id"]
    assert result[0]["availableFrom"].startswith("2026-01-01")
    assert (await gql(client, stranger, assigned))["data"]["myAssignedExams"] == []


@pytest.mark.asyncio
async def test_printing_job_query(client):
    owner, _, stranger = await setup_people(client)
    exam = (await gql(client, owner, 'mutation { createExam(data: {title: "e", examMode: "m", allowPrint: true}) { id } }'))["data"]["createExam"]
    job = (await gql(client, owner, 'mutation($e: UUID!) { createPrintingJob(data: {examId: $e, jobType: "pdf"}) { id } }', e=exam["id"]))["data"]["createPrintingJob"]

    one = "query($id: UUID!) { printingJob(id: $id) { printStatus } }"
    assert (await gql(client, owner, one, id=job["id"]))["data"]["printingJob"]["printStatus"] == "pending"
    assert error(await gql(client, stranger, one, id=job["id"])) == FORBIDDEN
    listed = "query($id: UUID!) { examPrintingJobs(examId: $id) { id } }"
    assert [j["id"] for j in (await gql(client, owner, listed, id=exam["id"]))["data"]["examPrintingJobs"]] == [job["id"]]


@pytest.mark.asyncio
async def test_queries_require_auth(client):
    for query in ("{ myOrganizations { id } }", "{ myExams { id } }", "{ publicCourses { id } }", "{ myAssignedExams { groupId } }"):
        response = (await client.post("/graphql", json={"query": query})).json()
        assert error(response) == "Not authenticated", query
