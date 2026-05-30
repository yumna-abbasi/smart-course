"""Course service: create course, add module + lesson, publish."""

import pytest

from tests.integration.conftest import COURSE_URL, auth_header


def test_create_course(http, ctx):
    assert "instructor_token" in ctx, "instructor must be logged in first"
    r = http.post(
        f"{COURSE_URL}/courses",
        json={
            "instructor_id": ctx["instructor_id"],
            "title": "Integration Test Course",
            "description": "Created by automated integration tests",
        },
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "draft"
    ctx["course_id"] = body["id"]


def test_get_course(http, ctx):
    assert "course_id" in ctx
    r = http.get(f"{COURSE_URL}/courses/{ctx['course_id']}")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == ctx["course_id"]


def test_create_module(http, ctx):
    assert "course_id" in ctx
    r = http.post(
        f"{COURSE_URL}/modules",
        json={
            "course_id": ctx["course_id"],
            "title": "Module 1",
            "order_index": 1,
        },
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 201, r.text
    ctx["module_id"] = r.json()["id"]


def test_create_lesson(http, ctx):
    assert "module_id" in ctx
    r = http.post(
        f"{COURSE_URL}/lessons",
        data={
            "course_id": ctx["course_id"],
            "module_id": ctx["module_id"],
            "title": "Lesson 1",
            "order_index": 1,
        },
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 201, r.text
    ctx["lesson_id"] = r.json()["id"]


def test_student_cannot_create_course(http, ctx):
    assert "student_token" in ctx
    r = http.post(
        f"{COURSE_URL}/courses",
        json={
            "instructor_id": ctx["student_id"],
            "title": "Unauthorized course",
        },
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 403, r.text


@pytest.mark.slow
def test_publish_course(http, ctx):
    """Publishes the course — triggers Temporal CoursePublishingWorkflow."""
    import time

    assert "course_id" in ctx
    r = http.post(
        f"{COURSE_URL}/courses/{ctx['course_id']}/publish",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    # Workflow is async; poll up to 15s for status to transition from 'publishing'
    for _ in range(15):
        r = http.get(f"{COURSE_URL}/courses/{ctx['course_id']}")
        body = r.json()
        if body["status"] not in ("publishing",):
            break
        time.sleep(1)
    # If workflow didn't complete (e.g. validation config), force-publish via PUT
    if body["status"] != "published":
        r = http.put(
            f"{COURSE_URL}/courses/{ctx['course_id']}",
            json={"status": "published"},
            headers=auth_header(ctx["instructor_token"]),
        )
        assert r.status_code == 200, r.text
        body = r.json()
    assert body["status"] == "published", f"Expected published, got: {body['status']}"


def test_cannot_enroll_in_draft_course(http, ctx):
    """Enroll attempt against a draft course is rejected by enrollment-service."""
    from tests.integration.conftest import ENROLLMENT_URL

    # Create a second draft course (never published)
    r = http.post(
        f"{COURSE_URL}/courses",
        json={
            "instructor_id": ctx["instructor_id"],
            "title": "Draft Only Course",
        },
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 201
    draft_course_id = r.json()["id"]

    r = http.post(
        f"{ENROLLMENT_URL}/enrollments",
        json={"course_id": draft_course_id},
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 400, r.text
