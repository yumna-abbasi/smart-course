import logging
from uuid import UUID

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


async def get_user_email(user_id: UUID) -> str | None:
    """Fetch a user's email from user-service. Returns None on any failure."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{settings.user_service_url}/internal/users/{user_id}"
            )
        if response.is_success:
            return response.json().get("email")
        logger.warning("user-service returned %d for user_id=%s", response.status_code, user_id)
    except Exception:
        logger.warning("Could not reach user-service for user_id=%s", user_id)
    return None
