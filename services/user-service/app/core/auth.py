from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from smartcourse_shared.auth import verify_token
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)

_credentials_error = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Verify the bearer token and hydrate the full User ORM object from the database.

    user-service is the only service that performs this DB lookup. All other
    services call verify_token() directly from smartcourse_shared and trust the
    JWT claims without hitting any database.
    """
    if credentials is None:
        raise _credentials_error
    try:
        payload = verify_token(credentials.credentials, settings.jwt_secret_key)
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError):
        raise _credentials_error

    user = db.get(User, user_id)
    if user is None:
        raise _credentials_error
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )
    return user


def require_instructor_or_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only instructors or admins can perform this action",
    )


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role == UserRole.admin:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only admins can perform this action",
    )
