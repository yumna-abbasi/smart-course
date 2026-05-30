"""Smoke test: verify all HTTP services are reachable and healthy."""

import pytest

from tests.integration.conftest import (
    ANALYTICS_URL,
    COURSE_URL,
    ENROLLMENT_URL,
    PROGRESS_URL,
    USER_URL,
)

SERVICES = [
    ("user-service",       USER_URL),
    ("course-service",     COURSE_URL),
    ("enrollment-service", ENROLLMENT_URL),
    ("progress-service",   PROGRESS_URL),
    ("analytics-service",  ANALYTICS_URL),
]


@pytest.mark.parametrize("name,base_url", SERVICES, ids=[s[0] for s in SERVICES])
def test_service_is_healthy(http, name, base_url):
    r = http.get(f"{base_url}/health")
    assert r.status_code == 200, f"{name} /health returned {r.status_code}: {r.text}"
    body = r.json()
    assert body.get("status") == "ok", f"{name} health body: {body}"
