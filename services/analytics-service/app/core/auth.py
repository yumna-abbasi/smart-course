import enum
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request, status

_missing_error = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


class UserRole(str, enum.Enum):
    student = "student"
    instructor = "instructor"
    admin = "admin"


@dataclass
class CurrentUser:
    id: UUID
    role: UserRole


def get_current_user(request: Request) -> CurrentUser:
    user_id = request.headers.get("X-User-Id")
    role = request.headers.get("X-User-Role")
    if not user_id or not role:
        raise _missing_error
    try:
        return CurrentUser(id=UUID(user_id), role=UserRole(role))
    except (ValueError, KeyError):
        raise _missing_error
