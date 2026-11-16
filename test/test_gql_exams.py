import pytest

from test.test_gql_organizations_groups import CREATE_GROUP, CREATE_ORG, gql, gql_test_db, token_for, user_id  # noqa: F401


CREATE_COURSE = """
mutation($org: UUID!) { createCourse(data: {organizationId: $org, title: "Matma"}) { id creatorId } }
"""
CREATE_EXAM = """
mutation($course: UUID) { createExam(data: {title: "Test", examMode: "online", courseId: $course}) { id courseId } }
"""
CREATE_QUESTION = """
mutation { createQuestion(data: {type: "single", questionText: "2+2?", maxScore: "1.00"}) { id maxScore } }
"""
ADD_EXAM_QUESTION = """
mutation($e: UUID!, $q: UUID!) { addExamQuestion(examId: $e, questionId: $q, position: 1) { id position } }
"""


@pytest.mark.asyncio
async def test_course_requires_organization_membership(client):
    owner = await token_for(client, "owner@test.com")
    member = await token_for(client, "member@test.com")
    stranger = await token_for(client, "stranger@test.com")
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]

    assert (await gql(client, stranger, CREATE_COURSE, org=org["id"]))["errors"][0]["message"] == "Not found or forbidden"

    add = "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }"
    await gql(client, owner, add, o=org["id"], u=await user_id(client, member))
    course = (await gql(client, member, CREATE_COURSE, org=org["id"]))["data"]["createCourse"]
    assert course["creatorId"] == await user_id(client, member)


@pytest.mark.asyncio
async def test_exam_relations_checked(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")
    org = (await gql(client, owner, CREATE_ORG, name="Szkoła"))["data"]["createOrganization"]
    course = (await gql(client, owner, CREATE_COURSE, org=org["id"]))["data"]["createCourse"]

    #cudzy kurs
    assert (await gql(client, stranger, CREATE_EXAM, course=course["id"]))["errors"][0]["message"] == "Not found or forbidden"
    exam = (await gql(client, owner, CREATE_EXAM, course=course["id"]))["data"]["createExam"]
    assert exam["courseId"] == course["id"]

    #odpięcie od kursu
    detach = "mutation($id: UUID!) { updateExam(id: $id, data: {courseId: null}) { courseId } }"
    assert (await gql(client, owner, detach, id=exam["id"]))["data"]["updateExam"]["courseId"] is None

    #pytanie obcego usera nie może trafić do egzaminu
    foreign_q = (await gql(client, stranger, CREATE_QUESTION))["data"]["createQuestion"]
    response = await gql(client, owner, ADD_EXAM_QUESTION, e=exam["id"], q=foreign_q["id"])
    assert response["errors"][0]["message"] == "Not found or forbidden"

    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    assert (await gql(client, owner, ADD_EXAM_QUESTION, e=exam["id"], q=question["id"]))["data"]["addExamQuestion"]["position"] == 1
    assert (await gql(client, owner, ADD_EXAM_QUESTION, e=exam["id"], q=question["id"]))["errors"][0]["message"] == "Question already in the exam"

    #usunięcie kursu kasuje egzamin? nie - egzamin już odpięty
    assert (await gql(client, owner, "mutation($id: UUID!) { deleteCourse(id: $id) }", id=course["id"]))["data"]["deleteCourse"] is True
    assert (await gql(client, owner, "mutation($id: UUID!) { deleteExam(id: $id) }", id=exam["id"]))["data"]["deleteExam"] is True


@pytest.mark.asyncio
async def test_exam_group_and_access_code(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")
    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    foreign_group = (await gql(client, stranger, CREATE_GROUP, name="1B"))["data"]["createStudentGroup"]

    assign = """mutation($e: UUID!, $g: UUID!, $from: DateTime) {
        assignExamGroup(examId: $e, groupId: $g, data: {availableFrom: $from}) { availableFrom } }"""
    assert (await gql(client, owner, assign, e=exam["id"], g=foreign_group["id"]))["errors"][0]["message"] == "Not found or forbidden"
    await gql(client, owner, assign, e=exam["id"], g=group["id"])
    #drugie wywołanie aktualizuje okno zamiast duplikatu
    updated = await gql(client, owner, assign, e=exam["id"], g=group["id"], **{"from": "2026-01-01T10:00:00+00:00"})
    assert updated["data"]["assignExamGroup"]["availableFrom"].startswith("2026-01-01")

    code = "mutation($e: UUID!) { createExamAccessCode(examId: $e, data: {maxUses: 5}) { id examCode maxUses } }"
    created = (await gql(client, owner, code, e=exam["id"]))["data"]["createExamAccessCode"]
    assert created["maxUses"] == 5 and created["examCode"]
    assert (await gql(client, stranger, code, e=exam["id"]))["errors"][0]["message"] == "Not found or forbidden"


@pytest.mark.asyncio
async def test_pool_chain_permissions(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")
    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]

    pool = (await gql(client, owner, 'mutation($e: UUID!) { createExamPool(examId: $e, data: {name: "P"}) { id } }', e=exam["id"]))["data"]["createExamPool"]
    group_q = 'mutation($p: UUID!, $n: Int!) { createExamPoolGroup(poolId: $p, groupName: "G", pickCount: $n) { id } }'
    assert (await gql(client, owner, group_q, p=pool["id"], n=0))["errors"][0]["message"] == "pickCount must be at least 1"
    pool_group = (await gql(client, owner, group_q, p=pool["id"], n=2))["data"]["createExamPoolGroup"]
    assert (await gql(client, stranger, group_q, p=pool["id"], n=2))["errors"][0]["message"] == "Not found or forbidden"

    add = "mutation($g: UUID!, $q: UUID!) { addPoolQuestion(groupId: $g, questionId: $q) { id } }"
    pool_question = (await gql(client, owner, add, g=pool_group["id"], q=question["id"]))["data"]["addPoolQuestion"]
    remove = "mutation($id: UUID!) { removePoolQuestion(id: $id) }"
    assert (await gql(client, stranger, remove, id=pool_question["id"]))["errors"][0]["message"] == "Not found or forbidden"
    assert (await gql(client, owner, remove, id=pool_question["id"]))["data"]["removePoolQuestion"] is True

    #usunięcie egzaminu z całym drzewem puli
    assert (await gql(client, owner, "mutation($id: UUID!) { deleteExam(id: $id) }", id=exam["id"]))["data"]["deleteExam"] is True


@pytest.mark.asyncio
async def test_question_options_and_printing(client):
    owner = await token_for(client, "owner@test.com")
    stranger = await token_for(client, "stranger@test.com")
    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    assert question["maxScore"] == "1.00"

    add = 'mutation($q: UUID!) { addQuestionOption(questionId: $q, data: {optionText: "4", position: 1, isCorrect: true}) { id isCorrect } }'
    option = (await gql(client, owner, add, q=question["id"]))["data"]["addQuestionOption"]
    assert (await gql(client, stranger, add, q=question["id"]))["errors"][0]["message"] == "Not found or forbidden"
    update = 'mutation($id: UUID!) { updateQuestionOption(id: $id, data: {isCorrect: false}) { isCorrect } }'
    assert (await gql(client, stranger, update, id=option["id"]))["errors"][0]["message"] == "Not found or forbidden"
    assert (await gql(client, owner, update, id=option["id"]))["data"]["updateQuestionOption"]["isCorrect"] is False

    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    job = 'mutation($e: UUID!) { createPrintingJob(data: {examId: $e, jobType: "pdf"}) { printStatus } }'
    assert (await gql(client, owner, job, e=exam["id"]))["errors"][0]["message"] == "Printing is disabled for this exam"
    await gql(client, owner, "mutation($id: UUID!) { updateExam(id: $id, data: {allowPrint: true}) { id } }", id=exam["id"])
    assert (await gql(client, owner, job, e=exam["id"]))["data"]["createPrintingJob"]["printStatus"] == "pending"

    assert (await gql(client, owner, "mutation($id: UUID!) { deleteQuestion(id: $id) }", id=question["id"]))["data"]["deleteQuestion"] is True


@pytest.mark.asyncio
async def test_db_errors_do_not_leak_sql(client):
    owner = await token_for(client, "owner@test.com")
    #za długi tekst i liczba poza zakresem kolumny -> czytelny błąd, bez SQL i parametrów
    response = await gql(client, owner, CREATE_ORG, name="x" * 300)
    assert response["errors"][0]["message"] == "Value too long or out of range"
    response = await gql(client, owner, 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "100000"}) { id } }')
    assert response["errors"][0]["message"] == "Value too long or out of range"
    response = await gql(client, owner, 'mutation($u: String) { updateProfile(data: {username: $u}) { username } }', u="x" * 300)
    assert response["errors"][0]["message"] == "Value too long or out of range"


@pytest.mark.asyncio
async def test_input_validation(client):
    owner = await token_for(client, "owner@test.com")
    response = await gql(client, owner, 'mutation { createExam(data: {title: "e", examMode: "m", timeLimitSeconds: -10}) { id } }')
    assert response["errors"][0]["message"] == "timeLimitSeconds must be at least 1"
    response = await gql(client, owner, 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "-1"}) { id } }')
    assert response["errors"][0]["message"] == "maxScore must be at least 0"

    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    group = (await gql(client, owner, CREATE_GROUP, name="1A"))["data"]["createStudentGroup"]
    assign = 'mutation($e: UUID!, $g: UUID!, $f: DateTime) { assignExamGroup(examId: $e, groupId: $g, data: {availableFrom: $f}) { examId } }'
    #data bez strefy czasowej zapisałaby się w strefie serwera
    response = await gql(client, owner, assign, e=exam["id"], g=group["id"], f="2026-01-01T10:00:00")
    assert response["errors"][0]["message"] == "Datetime must include a timezone offset"


@pytest.mark.asyncio
async def test_pool_question_duplicate(client):
    owner = await token_for(client, "owner@test.com")
    exam = (await gql(client, owner, CREATE_EXAM))["data"]["createExam"]
    question = (await gql(client, owner, CREATE_QUESTION))["data"]["createQuestion"]
    pool = (await gql(client, owner, 'mutation($e: UUID!) { createExamPool(examId: $e, data: {name: "P"}) { id } }', e=exam["id"]))["data"]["createExamPool"]
    group = (await gql(client, owner, 'mutation($p: UUID!) { createExamPoolGroup(poolId: $p, groupName: "G", pickCount: 1) { id } }', p=pool["id"]))["data"]["createExamPoolGroup"]

    add = "mutation($g: UUID!, $q: UUID!) { addPoolQuestion(groupId: $g, questionId: $q) { id } }"
    assert "data" in await gql(client, owner, add, g=group["id"], q=question["id"])
    assert (await gql(client, owner, add, g=group["id"], q=question["id"]))["errors"][0]["message"] == "Question already in the pool group"


@pytest.mark.asyncio
async def test_scalar_edge_cases(client):
    owner = await token_for(client, "owner@test.com")
    create = 'mutation($s: Decimal!) { createQuestion(data: {type: "s", questionText: "q", maxScore: $s}) { id } }'
    for value in ("NaN", "Infinity"):
        assert (await gql(client, owner, create, s=value))["errors"][0]["message"] == "maxScore must be a finite number"
    #błąd zmiennej (zły UUID) nie jest maskowany jako "Unexpected error."
    response = await gql(client, owner, "query($id: UUID!) { user(id: $id) { id } }", id="abc")
    assert response["errors"][0]["message"] != "Unexpected error."
