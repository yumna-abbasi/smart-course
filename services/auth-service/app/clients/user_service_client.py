import httpx

from app.core.config import settings


def create_user_profile(user_id: str, email: str, role: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        r = client.post(
            f"{settings.user_service_url}/internal/profiles",
            json={"user_id": user_id, "email": email, "role": role},
        )
        r.raise_for_status()


def delete_user_profile(user_id: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        r = client.delete(f"{settings.user_service_url}/internal/profiles/{user_id}")
        if r.status_code not in (200, 204, 404):
            r.raise_for_status()
