"""Enrollment service: enroll student, list enrollments, prevent duplicates."""

from tests.integration.conftest import ENROLLMENT_URL, auth_header


def test_enroll_student(http, ctx):
    assert "student_token" in ctx, "student must be logged in"
    assert "course_id" in ctx, "published course must exist"
    r = http.post(
        f"{ENROLLMENT_URL}/enrollments",
        json={"course_id": ctx["course_id"]},
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["course_id"] == ctx["course_id"]
    assert body["user_id"] == ctx["student_id"]
    assert body["status"] == "active"
    ctx["enrollment_id"] = body["id"]


def test_duplicate_enrollment_rejected(http, ctx):
    assert "enrollment_id" in ctx
    r = http.post(
        f"{ENROLLMENT_URL}/enrollments",
        json={"course_id": ctx["course_id"]},
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 409, r.text


def test_instructor_cannot_enroll(http, ctx):
    r = http.post(
        f"{ENROLLMENT_URL}/enrollments",
        json={"course_id": ctx["course_id"]},
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 403, r.text


def test_get_enrollment_by_id(http, ctx):
    assert "enrollment_id" in ctx
    r = http.get(
        f"{ENROLLMENT_URL}/enrollments/{ctx['enrollment_id']}",
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == ctx["enrollment_id"]


def test_list_student_enrollments(http, ctx):
    r = http.get(
        f"{ENROLLMENT_URL}/users/{ctx['student_id']}/enrollments",
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    ids = [e["id"] for e in r.json()]
    assert ctx["enrollment_id"] in ids


def test_cancel_then_reenroll_rejected(http, ctx):
    """Cancelling an enrollment marks it dropped; re-enroll should be rejected."""
    r = http.put(
        f"{ENROLLMENT_URL}/enrollments/{ctx['enrollment_id']}/cancel",
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "dropped"

    # Re-enroll (should fail — already enrolled record exists)
    r2 = http.post(
        f"{ENROLLMENT_URL}/enrollments",
        json={"course_id": ctx["course_id"]},
        headers=auth_header(ctx["student_token"]),
    )
    assert r2.status_code == 409, r2.text

    # Re-enroll with a fresh enrollment for progress tests
    # (use a second student account or re-use the existing enrollment_id downstream)
    # Restore ctx so progress tests can still proceed using the dropped enrollment_id.
    # Progress-service creates the row on first PUT, seeding from enrollment-service.
    # The enrollment is dropped but the progress endpoint still works with the ID.
