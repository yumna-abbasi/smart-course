"""User service: registration and login for instructor and student accounts."""

from tests.integration.conftest import (
    INSTRUCTOR_EMAIL,
    INSTRUCTOR_NAME,
    INSTRUCTOR_PASSWORD,
    STUDENT_EMAIL,
    STUDENT_NAME,
    STUDENT_PASSWORD,
    USER_URL,
)


def test_register_instructor(http, ctx):
    r = http.post(
        f"{USER_URL}/auth/register",
        json={
            "email": INSTRUCTOR_EMAIL,
            "password": INSTRUCTOR_PASSWORD,
            "full_name": INSTRUCTOR_NAME,
            "role": "instructor",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == INSTRUCTOR_EMAIL
    assert body["role"] == "instructor"
    ctx["instructor_id"] = body["id"]


def test_register_student(http, ctx):
    r = http.post(
        f"{USER_URL}/auth/register",
        json={
            "email": STUDENT_EMAIL,
            "password": STUDENT_PASSWORD,
            "full_name": STUDENT_NAME,
            "role": "student",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["role"] == "student"
    ctx["student_id"] = body["id"]


def test_login_instructor(http, ctx):
    r = http.post(
        f"{USER_URL}/auth/login",
        json={"email": INSTRUCTOR_EMAIL, "password": INSTRUCTOR_PASSWORD},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "access_token" in body
    ctx["instructor_token"] = body["access_token"]


def test_login_student(http, ctx):
    r = http.post(
        f"{USER_URL}/auth/login",
        json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "access_token" in body
    ctx["student_token"] = body["access_token"]


def test_duplicate_registration_rejected(http):
    r = http.post(
        f"{USER_URL}/auth/register",
        json={
            "email": INSTRUCTOR_EMAIL,
            "password": INSTRUCTOR_PASSWORD,
            "full_name": INSTRUCTOR_NAME,
            "role": "instructor",
        },
    )
    assert r.status_code == 409, r.text


def test_wrong_password_rejected(http):
    r = http.post(
        f"{USER_URL}/auth/login",
        json={"email": INSTRUCTOR_EMAIL, "password": "WrongPassword999!"},
    )
    assert r.status_code == 401, r.text
