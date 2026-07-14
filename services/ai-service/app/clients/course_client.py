import httpx

from app.core.config import settings


def get_chunks_by_course(course_id: str) -> list[dict]:
    with httpx.Client() as client:
        response = client.get(
            f"{settings.course_service_url}/internal/courses/{course_id}/chunks",
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()
