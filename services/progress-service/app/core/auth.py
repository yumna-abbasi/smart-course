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
    if credentials is None:
        raise _credentials_error
    try:
        payload = verify_token(credentials.credentials, settings.jwt_secret_key)
        return CurrentUser(id=UUID(payload["sub"]), role=UserRole(payload["role"]))
    except (ValueError, KeyError):
        raise _credentials_error
