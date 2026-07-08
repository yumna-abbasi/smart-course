"""Progress service: seed progress row, update percentage, complete course."""

import pytest

from tests.integration.conftest import PROGRESS_URL, auth_header


def test_update_progress_seeds_row(http, ctx):
    """Seed progress row directly then verify PUT update works."""
    import subprocess

    assert "enrollment_id" in ctx, "enrollment must exist"
    # Pre-seed the progress row directly via psql (avoids enrollment-service network call
    # for the initial row creation, which requires service-to-service auth).
    sql = (
        f"INSERT INTO progress.learner_progress "
        f"(enrollment_id, user_id, course_id, enrollment_status, completion_percentage, total_lessons, completed_lessons) "
        f"VALUES ('{ctx['enrollment_id']}'::uuid, '{ctx['student_id']}'::uuid, '{ctx['course_id']}'::uuid, "
        f"'active', 0.0, 0, 0) ON CONFLICT (enrollment_id) DO NOTHING;"
    )
    subprocess.run(
        ["docker", "exec", "smartcourse-postgres-progress",
         "psql", "-U", "smartcourse", "-d", "progress_db", "-c", sql],
        check=True, capture_output=True,
    )
    r = http.put(
        f"{PROGRESS_URL}/progress/{ctx['enrollment_id']}",
        json={"completion_percentage": 50.0},
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["enrollment_id"] == ctx["enrollment_id"]
    assert body["completion_percentage"] == 50.0
    ctx["progress_id"] = body["id"]


def test_get_progress_by_student_course(http, ctx):
    r = http.get(
        f"{PROGRESS_URL}/progress/{ctx['student_id']}/{ctx['course_id']}",
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["completion_percentage"] == 50.0


def test_progress_update_requires_auth(http, ctx):
    r = http.put(
        f"{PROGRESS_URL}/progress/{ctx['enrollment_id']}",
        json={"completion_percentage": 75.0},
    )
    assert r.status_code == 401, r.text


def test_other_student_cannot_update_progress(http, ctx):
    """A different student cannot update another student's progress."""
    # Register and login a third user to verify the 403 path
    from tests.integration.conftest import USER_URL
    import time

    other_email = f"other_{int(time.time())}@test.local"
    http.post(
        f"{USER_URL}/auth/register",
        json={
            "email": other_email,
            "password": "TestPass123!",
            "full_name": "Other Student",
            "role": "student",
        },
    )
    login_r = http.post(
        f"{USER_URL}/auth/login",
        json={"email": other_email, "password": "TestPass123!"},
    )
    other_token = login_r.json()["access_token"]

    r = http.put(
        f"{PROGRESS_URL}/progress/{ctx['enrollment_id']}",
        json={"completion_percentage": 99.0},
        headers=auth_header(other_token),
    )
    assert r.status_code == 403, r.text


@pytest.mark.slow
def test_complete_course(http, ctx):
    """
    Marking progress as completed triggers:
    - COURSE_COMPLETED Kafka event
    - generate_certificate Celery task (dispatched directly, no Temporal workflow)
    """
    r = http.put(
        f"{PROGRESS_URL}/progress/{ctx['enrollment_id']}",
        json={
            "completion_percentage": 100.0,
            "status": "completed",
        },
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["completion_percentage"] == 100.0
    assert body["status"] == "completed"
    assert body["completed_at"] is not None
