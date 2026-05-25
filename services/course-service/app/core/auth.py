import enum
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from smartcourse_shared.auth import verify_token
from app.core.config import settings

bearer_scheme = HTTPBearer(auto_error=False)

_credentials_error = HTTPException(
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


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    """Verify the bearer token and return a lightweight CurrentUser from JWT claims.

    course-service never queries the users table — it trusts the JWT payload.
    Only user-service does a DB lookup to hydrate the full User ORM object.
    """
    if credentials is None:
        raise _credentials_error
    try:
        payload = verify_token(credentials.credentials, settings.jwt_secret_key)
        return CurrentUser(id=UUID(payload["sub"]), role=UserRole(payload["role"]))
    except (ValueError, KeyError):
        raise _credentials_error


def require_instructor_or_admin(
    current_user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only instructors or admins can perform this action",
    )


def require_admin(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if current_user.role == UserRole.admin:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only admins can perform this action",
    )
