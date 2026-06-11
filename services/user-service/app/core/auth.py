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


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    role: str


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    """Verify the bearer token and return a lightweight CurrentUser from JWT claims only.
    No database lookup — all services trust the signed JWT payload."""
    if credentials is None:
        raise _credentials_error
    try:
        payload = verify_token(credentials.credentials, settings.jwt_secret_key)
        return CurrentUser(id=UUID(payload["sub"]), role=payload["role"])
    except Exception:
        raise _credentials_error


def require_admin(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user
