import httpx

from app.core.config import settings


async def get_course(course_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.course_service_url}/internal/courses/{course_id}",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()


async def validate_for_publishing(course_id: str, actor_user_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.course_service_url}/internal/courses/{course_id}/validate-for-publishing",
            json={"actor_user_id": actor_user_id},
            timeout=15.0,
        )
        response.raise_for_status()
        return response.json()


async def create_content_snapshot(course_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.course_service_url}/internal/courses/{course_id}/content-snapshot",
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def finalize_publication(
    course_id: str, ok: bool, reason: str | None
) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.patch(
            f"{settings.course_service_url}/internal/courses/{course_id}/finalize-publication",
            json={"ok": ok, "reason": reason},
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()


def get_content_version(version_id: str) -> dict:
    with httpx.Client() as client:
        response = client.get(
            f"{settings.course_service_url}/internal/course-content-versions/{version_id}",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()


def mark_content_processed(version_id: str) -> dict:
    with httpx.Client() as client:
        response = client.patch(
            f"{settings.course_service_url}/internal/course-content-versions/{version_id}/mark-processed",
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def mark_content_ready(content_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.patch(
            f"{settings.course_service_url}/internal/contents/{content_id}/mark-ready",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()


def create_chunks(course_id: str, chunks: list[dict]) -> list[dict]:
    with httpx.Client() as client:
        response = client.post(
            f"{settings.course_service_url}/internal/courses/{course_id}/chunks",
            json=chunks,
            timeout=60.0,
        )
        response.raise_for_status()
        return response.json()
