"""
Shared fixtures and constants for integration tests.

Prerequisites: all services must be running.
  docker compose up --build

Run:
  pytest tests/integration/ -v
  pytest tests/integration/ -v -k "not slow"
"""

import os
import time

import httpx
import pytest

# ── Service URLs (override via environment for CI/CD) ───────────────────────

USER_URL       = os.getenv("USER_SERVICE_URL",       "http://localhost:8001")
COURSE_URL     = os.getenv("COURSE_SERVICE_URL",     "http://localhost:8002")
ENROLLMENT_URL = os.getenv("ENROLLMENT_SERVICE_URL", "http://localhost:8003")
PROGRESS_URL   = os.getenv("PROGRESS_SERVICE_URL",   "http://localhost:8004")
ANALYTICS_URL  = os.getenv("ANALYTICS_SERVICE_URL",  "http://localhost:8005")

# ── Unique seed so re-runs don't clash on email uniqueness ──────────────────

_RUN = int(time.time())

INSTRUCTOR_EMAIL    = f"instructor_{_RUN}@test.local"
INSTRUCTOR_PASSWORD = "TestPass123!"
INSTRUCTOR_NAME     = "Test Instructor"

STUDENT_EMAIL    = f"student_{_RUN}@test.local"
STUDENT_PASSWORD = "TestPass123!"
STUDENT_NAME     = "Test Student"


# ── Session-scoped fixtures ─────────────────────────────────────────────────

@pytest.fixture(scope="session")
def http() -> httpx.Client:
    """A single httpx client reused for the whole test session."""
    with httpx.Client(timeout=15.0) as client:
        yield client


@pytest.fixture(scope="session")
def ctx() -> dict:
    """
    Mutable state bag shared across the whole session.
    Keys populated as tests run:
      instructor_token, instructor_id,
      student_token, student_id,
      course_id, module_id, lesson_id,
      enrollment_id, progress_id
    """
    return {}


# ── Helpers ─────────────────────────────────────────────────────────────────

def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
