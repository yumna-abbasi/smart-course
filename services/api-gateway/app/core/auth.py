from fastapi import HTTPException, Request, status

from smartcourse_shared.auth import verify_token
from app.core.config import settings
from app.core.routes import PUBLIC_ROUTES


def verify_request_auth(request: Request) -> dict | None:
    """Verify the JWT on the incoming request.

    Returns the decoded payload if the token is valid.
    Returns None for public routes that don't require a token.
    Raises HTTP 401 if a token is required but missing/invalid.
    """
    method = request.method
    path = request.url.path

    if (method, path) in PUBLIC_ROUTES:
        return None

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header.removeprefix("Bearer ").strip()
    try:
        return verify_token(token, settings.jwt_secret_key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
