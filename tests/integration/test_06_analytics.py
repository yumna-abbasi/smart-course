"""
Analytics service: read endpoints return correct shapes.

Note: fact tables are populated asynchronously via Kafka consumers.
These tests verify the API contract (schema + auth), not exact counts —
counts depend on how quickly analytics-service has consumed the events.
"""

from tests.integration.conftest import ANALYTICS_URL, auth_header


def test_total_students_requires_auth(http):
    r = http.get(f"{ANALYTICS_URL}/analytics/total-students")
    assert r.status_code == 401, r.text


def test_student_cannot_read_analytics(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/total-students",
        headers=auth_header(ctx["student_token"]),
    )
    assert r.status_code == 403, r.text


def test_total_students(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/total-students",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "value" in body
    assert isinstance(body["value"], int)
    assert body["value"] >= 0


def test_total_instructors(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/total-instructors",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["value"], int)


def test_total_courses_published(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/total-courses-published",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["value"], int)


def test_new_enrollments_over_time(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/new-enrollments-over-time",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)


def test_new_enrollments_date_filter(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/new-enrollments-over-time",
        params={"start_date": "2020-01-01", "end_date": "2099-12-31"},
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text


def test_most_popular_courses(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/most-popular-courses",
        params={"limit": 5},
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body, list)
    for item in body:
        assert "course_id" in item
        assert "enrollments" in item


def test_course_completion_rate(http, ctx):
    r = http.get(
        f"{ANALYTICS_URL}/analytics/course-completion-rate",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "total_enrollments" in body
    assert "total_completions" in body
    assert "completion_rate_percentage" in body
    assert 0.0 <= body["completion_rate_percentage"] <= 100.0


def test_failed_events_admin_only(http, ctx):
    """Failed events endpoint is accessible to instructors and admins."""
    r = http.get(
        f"{ANALYTICS_URL}/analytics/failed-events",
        headers=auth_header(ctx["instructor_token"]),
    )
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)
