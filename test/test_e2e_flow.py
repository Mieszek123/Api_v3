"""Pełny przebieg aplikacji: użytkownicy, tworzenie wszystkiego, odczyt każdą rolą, usuwanie i sprawdzenie sierot w bazie."""

import pytest

from sqlalchemy import func, select, update

from app.models import (
    Answer,
    Base,
    ExamInstance,
    ExamInstanceQuestion,
    Role,
    User,
)
from test.conftest import TestSessionLocal
from test.test_gql_organizations_groups import gql, gql_test_db, token_for, user_id  # noqa: F401


def data(response, name):
    assert "errors" not in response, response
    return response["data"][name]


def error(response):
    return response["errors"][0]["message"]


async def make_superuser(email):
    async with TestSessionLocal() as session:
        await session.execute(update(User).where(User.email == email).values(is_superuser=True))
        await session.commit()


async def row_counts():
    async with TestSessionLocal() as session:
        return {
            table.name: await session.scalar(select(func.count()).select_from(table))
            for table in Base.metadata.sorted_tables
        }


@pytest.mark.asyncio
async def test_full_application_flow(client):
    #################
    # użytkownicy
    #################
    teacher = await token_for(client, "teacher@test.com")
    member = await token_for(client, "member@test.com")
    student1 = await token_for(client, "student1@test.com")
    student2 = await token_for(client, "student2@test.com")
    stranger = await token_for(client, "stranger@test.com")
    admin = await token_for(client, "admin@test.com")
    await make_superuser("admin@test.com")

    ids = {name: await user_id(client, token) for name, token in
           [("teacher", teacher), ("member", member), ("student1", student1), ("student2", student2), ("stranger", stranger)]}

    profile = data(await gql(client, teacher, 'mutation { updateProfile(data: {username: "pan_jan", firstName: "Jan"}) { username } }'), "updateProfile")
    assert profile == {"username": "pan_jan"}
    assert data(await gql(client, teacher, "{ me { profile { firstName } } }"), "me")["profile"]["firstName"] == "Jan"

    #role: tylko superuser
    async with TestSessionLocal() as session:
        session.add(Role(id=100, name="observer"))
        await session.commit()
    assign_role = "mutation($u: UUID!) { assignRole(userId: $u, roleId: 100) }"
    assert error(await gql(client, teacher, assign_role, u=ids["teacher"])) == "Forbidden"
    assert data(await gql(client, admin, assign_role, u=ids["teacher"]), "assignRole") is True
    assert error(await gql(client, admin, assign_role, u=ids["teacher"])) == "User or role not found, or role already assigned"
    roles = data(await gql(client, teacher, "{ me { roles { name } } }"), "me")["roles"]
    assert sorted(role["name"] for role in roles) == ["observer", "teacher"]

    #################
    # organizacja, kurs
    #################
    org = data(await gql(client, teacher, 'mutation { createOrganization(data: {name: "Liceum", type: "school"}) { id } }'), "createOrganization")
    data(await gql(client, teacher, "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }", o=org["id"], u=ids["member"]), "addOrganizationMember")
    course = data(await gql(client, teacher, 'mutation($o: UUID!) { createCourse(data: {organizationId: $o, title: "Matematyka", price: "99.99"}) { id price } }', o=org["id"]), "createCourse")
    assert course["price"] == "99.99"
    member_course = data(await gql(client, member, 'mutation($o: UUID!) { createCourse(data: {organizationId: $o, title: "Fizyka"}) { id } }', o=org["id"]), "createCourse")

    assert len(data(await gql(client, member, "query($o: UUID!) { organizationCourses(organizationId: $o) { id } }", o=org["id"]), "organizationCourses")) == 2
    assert error(await gql(client, stranger, "query($o: UUID!) { organizationCourses(organizationId: $o) { id } }", o=org["id"])) == "Not found or forbidden"
    #członek nie edytuje cudzego kursu
    assert error(await gql(client, member, 'mutation($id: UUID!) { updateCourse(id: $id, data: {title: "X"}) { id } }', id=course["id"])) == "Not found or forbidden"

    #################
    # bank pytań
    #################
    q1 = data(await gql(client, teacher, 'mutation { createQuestion(data: {type: "single", questionText: "2+2?", maxScore: "2"}) { id } }'), "createQuestion")
    q2 = data(await gql(client, teacher, 'mutation { createQuestion(data: {type: "open", questionText: "Opisz", maxScore: "5"}) { id } }'), "createQuestion")
    for position, (text, correct) in enumerate([("4", True), ("5", False)]):
        data(await gql(client, teacher, "mutation($q: UUID!, $t: String!, $p: Int!, $c: Boolean!) { addQuestionOption(questionId: $q, data: {optionText: $t, position: $p, isCorrect: $c}) { id } }", q=q1["id"], t=text, p=position, c=correct), "addQuestionOption")
    media = data(await gql(client, teacher, 'mutation($q: UUID!) { addQuestionMedia(questionId: $q, data: {mediaUrl: "https://x/img.png", mediaType: "image", position: 0}) { id } }', q=q1["id"]), "addQuestionMedia")
    options = data(await gql(client, teacher, "query($q: UUID!) { questionOptions(questionId: $q) { id optionText isCorrect } }", q=q1["id"]), "questionOptions")
    assert [o["optionText"] for o in options] == ["4", "5"]

    #################
    # egzamin
    #################
    exam = data(await gql(client, teacher, 'mutation($c: UUID!) { createExam(data: {title: "Sprawdzian", examMode: "online", courseId: $c, timeLimitSeconds: 3600, allowPrint: true}) { id } }', c=course["id"]), "createExam")
    e = exam["id"]
    eq = data(await gql(client, teacher, "mutation($e: UUID!, $q: UUID!) { addExamQuestion(examId: $e, questionId: $q, position: 0, isMandatory: true) { id } }", e=e, q=q1["id"]), "addExamQuestion")
    pool = data(await gql(client, teacher, 'mutation($e: UUID!) { createExamPool(examId: $e, data: {name: "Losowe"}) { id } }', e=e), "createExamPool")
    pool_group = data(await gql(client, teacher, 'mutation($p: UUID!) { createExamPoolGroup(poolId: $p, groupName: "Otwarte", pickCount: 1) { id } }', p=pool["id"]), "createExamPoolGroup")
    pool_question = data(await gql(client, teacher, "mutation($g: UUID!, $q: UUID!) { addPoolQuestion(groupId: $g, questionId: $q) { id } }", g=pool_group["id"], q=q2["id"]), "addPoolQuestion")
    code = data(await gql(client, teacher, "mutation($e: UUID!) { createExamAccessCode(examId: $e, data: {maxUses: 30, expiresAt: \"2026-12-31T23:59:00+01:00\"}) { id examCode } }", e=e), "createExamAccessCode")

    group = data(await gql(client, teacher, 'mutation { createStudentGroup(data: {name: "3A"}) { id } }'), "createStudentGroup")
    for student in ("student1", "student2"):
        data(await gql(client, teacher, "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }", g=group["id"], u=ids[student]), "addGroupStudent")
    data(await gql(client, teacher, 'mutation($e: UUID!, $g: UUID!) { assignExamGroup(examId: $e, groupId: $g, data: {availableFrom: "2026-11-20T08:00:00+01:00", availableUntil: "2026-11-20T09:00:00+01:00"}) { examId } }', e=e, g=group["id"]), "assignExamGroup")

    #student: nieopublikowany niewidoczny, po publikacji widoczny
    assert data(await gql(client, student1, "{ myAssignedExams { exam { id } } }"), "myAssignedExams") == []
    data(await gql(client, teacher, "mutation($id: UUID!) { updateExam(id: $id, data: {isPublished: true}) { id } }", id=e), "updateExam")
    assigned = data(await gql(client, student1, "{ myAssignedExams { exam { id title } availableFrom availableUntil } }"), "myAssignedExams")
    assert assigned[0]["exam"]["id"] == e
    assert assigned[0]["availableFrom"] == "2026-11-20T07:00:00+00:00"
    assert data(await gql(client, student1, "{ joinedStudentGroups { name } }"), "joinedStudentGroups") == [{"name": "3A"}]
    #student nie widzi egzaminu od strony autora ani poprawnych odpowiedzi
    assert error(await gql(client, student1, "query($id: UUID!) { examQuestions(examId: $id) { id } }", id=e)) == "Not found or forbidden"
    assert error(await gql(client, student1, "query($q: UUID!) { questionOptions(questionId: $q) { isCorrect } }", q=q1["id"])) == "Not found or forbidden"

    job = data(await gql(client, teacher, 'mutation($e: UUID!) { createPrintingJob(data: {examId: $e, jobType: "pdf"}) { id } }', e=e), "createPrintingJob")

    #pełny podgląd autora
    reads = {
        "myExams": ("{ myExams { id } }", {}),
        "courseExams": ("query($c: UUID!) { courseExams(courseId: $c) { id } }", {"c": course["id"]}),
        "examQuestions": ("query($e: UUID!) { examQuestions(examId: $e) { id } }", {"e": e}),
        "examGroups": ("query($e: UUID!) { examGroups(examId: $e) { groupId } }", {"e": e}),
        "examAccessCodes": ("query($e: UUID!) { examAccessCodes(examId: $e) { examCode } }", {"e": e}),
        "examPools": ("query($e: UUID!) { examPools(examId: $e) { id } }", {"e": e}),
        "examPoolGroups": ("query($p: UUID!) { examPoolGroups(poolId: $p) { id } }", {"p": pool["id"]}),
        "poolQuestions": ("query($g: UUID!) { poolQuestions(groupId: $g) { id } }", {"g": pool_group["id"]}),
        "examPrintingJobs": ("query($e: UUID!) { examPrintingJobs(examId: $e) { id } }", {"e": e}),
        "groupStudents": ("query($g: UUID!) { groupStudents(groupId: $g) { id } }", {"g": group["id"]}),
        "organizationMembers": ("query($o: UUID!) { organizationMembers(organizationId: $o) { id } }", {"o": org["id"]}),
    }
    expected = {"groupStudents": 2}
    for name, (query, variables) in reads.items():
        assert len(data(await gql(client, teacher, query, **variables), name)) == expected.get(name, 1), name

    #superuser widzi i edytuje cudze
    assert data(await gql(client, admin, "query($id: UUID!) { exam(id: $id) { id } }", id=e), "exam")["id"] == e

    #################
    # podejście studenta (brak mutacji, wstawiamy do bazy)
    #################
    async with TestSessionLocal() as session:
        instance = ExamInstance(exam_id=exam["id"], user_id=ids["student1"], status="finished")
        session.add(instance)
        await session.flush()
        instance_question = ExamInstanceQuestion(exam_instance_id=instance.id, question_id=q1["id"], position=0, origin="fixed")
        session.add(instance_question)
        await session.flush()
        session.add(Answer(exam_instance_question_id=instance_question.id, text_answer="4", graded_by=ids["teacher"]))
        await session.commit()
    assert len(data(await gql(client, teacher, "query($e: UUID!) { examInstances(examId: $e) { id status } }", e=e), "examInstances")) == 1

    #################
    # usuwanie, od liści do korzenia
    #################
    remove_member = "mutation($o: UUID!, $u: UUID!) { removeOrganizationMember(organizationId: $o, userId: $u) }"
    assert data(await gql(client, teacher, remove_member, o=org["id"], u=ids["member"]), "removeOrganizationMember") is True
    #były członek traci dostęp do organizacji, ale jego kurs zostaje
    assert error(await gql(client, member, "query($o: UUID!) { organization(id: $o) { id } }", o=org["id"])) == "Not found or forbidden"
    assert data(await gql(client, member, "{ myCourses { id } }"), "myCourses") == [{"id": member_course["id"]}]

    remove_student = "mutation($g: UUID!, $u: UUID!) { removeGroupStudent(groupId: $g, userId: $u) }"
    assert data(await gql(client, teacher, remove_student, g=group["id"], u=ids["student2"]), "removeGroupStudent") is True
    assert data(await gql(client, student2, "{ myAssignedExams { exam { id } } }"), "myAssignedExams") == []

    assert data(await gql(client, teacher, "mutation($e: UUID!, $g: UUID!) { unassignExamGroup(examId: $e, groupId: $g) }", e=e, g=group["id"]), "unassignExamGroup") is True
    assert data(await gql(client, teacher, "mutation($e: UUID!, $g: UUID!) { unassignExamGroup(examId: $e, groupId: $g) }", e=e, g=group["id"]), "unassignExamGroup") is False
    assert data(await gql(client, student1, "{ myAssignedExams { exam { id } } }"), "myAssignedExams") == []

    deletes = [
        ("deleteExamAccessCode", code["id"]),
        ("removePoolQuestion", pool_question["id"]),
        ("deleteExamPoolGroup", pool_group["id"]),
        ("deleteExamPool", pool["id"]),
        ("removeExamQuestion", eq["id"]),
        ("deleteQuestionOption", options[1]["id"]),
        ("deleteQuestionMedia", media["id"]),
        ("deletePrintingJob", job["id"]),
    ]
    for name, obj_id in deletes:
        mutation = f"mutation($id: UUID!) {{ {name}(id: $id) }}"
        assert error(await gql(client, stranger, mutation, id=obj_id)) == "Not found or forbidden", name
        assert data(await gql(client, teacher, mutation, id=obj_id), name) is True, name
        assert error(await gql(client, teacher, mutation, id=obj_id)) == "Not found or forbidden", name

    #pytanie z podejścia studenta: usunięcie zablokowane, archiwizacja działa
    delete_question = "mutation($id: UUID!) { deleteQuestion(id: $id) }"
    assert error(await gql(client, teacher, delete_question, id=q1["id"])) == "Question was used in exam attempts, archive it instead"
    data(await gql(client, teacher, "mutation($id: UUID!) { updateQuestion(id: $id, data: {isArchived: true}) { id } }", id=q1["id"]), "updateQuestion")
    assert [q["id"] for q in data(await gql(client, teacher, "{ myQuestions { id } }"), "myQuestions")] == [q2["id"]]

    #usunięcie kursu kasuje egzamin razem z podejściem i odpowiedzią
    assert data(await gql(client, teacher, "mutation($id: UUID!) { deleteCourse(id: $id) }", id=course["id"]), "deleteCourse") is True
    assert error(await gql(client, teacher, "query($id: UUID!) { exam(id: $id) { id } }", id=e)) == "Not found or forbidden"
    counts = await row_counts()
    assert counts["exams"] == 0 and counts["exam_instances"] == 0 and counts["answers"] == 0

    #teraz pytanie można usunąć
    assert data(await gql(client, teacher, delete_question, id=q1["id"]), "deleteQuestion") is True
    assert data(await gql(client, teacher, delete_question, id=q2["id"]), "deleteQuestion") is True
    assert data(await gql(client, teacher, "mutation($id: UUID!) { deleteStudentGroup(id: $id) }", id=group["id"]), "deleteStudentGroup") is True
    #organizacja kasuje też kurs członka
    assert data(await gql(client, teacher, "mutation($id: UUID!) { deleteOrganization(id: $id) }", id=org["id"]), "deleteOrganization") is True
    assert data(await gql(client, member, "{ myCourses { id } }"), "myCourses") == []

    counts = await row_counts()
    leftovers = {table: n for table, n in counts.items() if n and table not in ("users", "user_profiles", "roles", "user_roles", "permissions", "role_permissions", "refresh_tokens")}
    assert leftovers == {}, leftovers


@pytest.mark.asyncio
async def test_delete_user_cascades(client):
    """Usunięcie konta (REST, superuser) kasuje wszystko, co user posiadał, i nie psuje cudzych danych."""
    teacher = await token_for(client, "teacher@test.com")
    student = await token_for(client, "student@test.com")
    admin = await token_for(client, "admin@test.com")
    await make_superuser("admin@test.com")
    teacher_id = await user_id(client, teacher)
    student_id = await user_id(client, student)

    await gql(client, teacher, 'mutation { updateProfile(data: {username: "t"}) { username } }')
    org = data(await gql(client, teacher, 'mutation { createOrganization(data: {name: "Liceum", type: "school"}) { id } }'), "createOrganization")
    await gql(client, teacher, "mutation($o: UUID!, $u: UUID!) { addOrganizationMember(organizationId: $o, userId: $u) }", o=org["id"], u=student_id)
    group = data(await gql(client, teacher, 'mutation { createStudentGroup(data: {name: "3A"}) { id } }'), "createStudentGroup")
    await gql(client, teacher, "mutation($g: UUID!, $u: UUID!) { addGroupStudent(groupId: $g, userId: $u) }", g=group["id"], u=student_id)
    question = data(await gql(client, teacher, 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "1"}) { id } }'), "createQuestion")
    exam = data(await gql(client, teacher, 'mutation { createExam(data: {title: "E", examMode: "m"}) { id } }'), "createExam")
    await gql(client, teacher, "mutation($e: UUID!, $q: UUID!) { addExamQuestion(examId: $e, questionId: $q, position: 0) { id } }", e=exam["id"], q=question["id"])

    #student ma własny egzamin i pytanie, które przeżyją usunięcie nauczyciela
    student_question = data(await gql(client, student, 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "1"}) { id } }'), "createQuestion")

    #zwykły user nie usunie cudzego konta
    response = await client.delete(f"/users/{teacher_id}", headers={"Authorization": f"Bearer {student}"})
    assert response.status_code == 403
    response = await client.delete(f"/users/{teacher_id}", headers={"Authorization": f"Bearer {admin}"})
    assert response.status_code == 204, response.text

    counts = await row_counts()
    for table in ("organizations", "organization_members", "student_groups", "group_students", "exams", "exam_questions", "user_profiles"):
        assert counts[table] == 0, table
    assert counts["questions"] == 1
    assert data(await gql(client, student, "query($id: UUID!) { question(id: $id) { id } }", id=student_question["id"]), "question")["id"] == student_question["id"]
    assert data(await gql(client, student, "{ joinedStudentGroups { id } }"), "joinedStudentGroups") == []
    #token usuniętego usera przestaje działać
    assert data(await gql(client, teacher, "{ me { id } }"), "me") is None


@pytest.mark.asyncio
async def test_delete_grader_keeps_answer(client):
    """graded_by ma SET NULL: usunięcie oceniającego zostawia odpowiedź studenta."""
    grader = await token_for(client, "grader@test.com")
    owner = await token_for(client, "owner@test.com")
    admin = await token_for(client, "admin@test.com")
    await make_superuser("admin@test.com")
    grader_id = await user_id(client, grader)
    owner_id = await user_id(client, owner)

    question = data(await gql(client, owner, 'mutation { createQuestion(data: {type: "s", questionText: "q", maxScore: "1"}) { id } }'), "createQuestion")
    exam = data(await gql(client, owner, 'mutation { createExam(data: {title: "E", examMode: "m"}) { id } }'), "createExam")
    async with TestSessionLocal() as session:
        instance = ExamInstance(exam_id=exam["id"], user_id=owner_id, status="finished")
        session.add(instance)
        await session.flush()
        instance_question = ExamInstanceQuestion(exam_instance_id=instance.id, question_id=question["id"], position=0, origin="fixed")
        session.add(instance_question)
        await session.flush()
        session.add(Answer(exam_instance_question_id=instance_question.id, graded=True, graded_by=grader_id))
        await session.commit()

    response = await client.delete(f"/users/{grader_id}", headers={"Authorization": f"Bearer {admin}"})
    assert response.status_code == 204, response.text
    async with TestSessionLocal() as session:
        answer = await session.scalar(select(Answer))
    assert answer is not None and answer.graded_by is None
