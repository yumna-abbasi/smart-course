from uuid import UUID

import httpx
from fastapi import HTTPException, status

from app.core.config import settings


def create_user(email: str, password: str, full_name: str, role: str) -> dict:
    try:
        response = httpx.post(
            f"{settings.auth_service_url}/internal/users",
            json={"email": email, "password": password, "full_name": full_name, "role": role},
            timeout=5.0,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service is unreachable")
    if response.status_code == status.HTTP_409_CONFLICT:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists")
    if not response.is_success:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service returned an unexpected error")
    return response.json()


def update_password(user_id: UUID, password: str) -> None:
    try:
        response = httpx.patch(
            f"{settings.auth_service_url}/internal/users/{user_id}/password",
            json={"password": password},
            timeout=5.0,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service is unreachable")
    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not response.is_success:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service returned an unexpected error")
