from uuid import UUID

import httpx
from fastapi import HTTPException, status

from app.core.config import settings


async def get_enrollment(enrollment_id: UUID) -> dict:
    """Fetch an enrollment from enrollment-service for validation.

    Returns the enrollment dict on success.
    Raises HTTPException(404) when the enrollment does not exist.
    Raises HTTPException(503) when enrollment-service is unreachable.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{settings.enrollment_service_url}/internal/enrollments/{enrollment_id}"
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unreachable",
        )
    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enrollment not found",
        )
    if not response.is_success:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service returned an unexpected error",
        )
    return response.json()
