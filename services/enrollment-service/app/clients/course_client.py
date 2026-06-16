from uuid import UUID

import httpx
from fastapi import HTTPException, status

from app.core.config import settings


async def get_course(course_id: UUID) -> dict:
    """Fetch a course from course-service.

    Returns the course dict on success.
    Raises HTTPException(404) when the course does not exist.
    Raises HTTPException(503) when course-service is unreachable or returns an error.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{settings.course_service_url}/courses/{course_id}"
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Course service is unreachable",
        )
    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found",
        )
    if not response.is_success:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Course service returned an unexpected error",
        )
    return response.json()
