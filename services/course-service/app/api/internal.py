import logging
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.course import ContentChunkCreate, ContentChunkRead
from app.service import internal as internal_service

router = APIRouter(prefix="/internal", tags=["internal"])
logger = logging.getLogger(__name__)


class ValidateRequest(BaseModel):
    actor_user_id: str


class FinalizeRequest(BaseModel):
    ok: bool
    reason: str | None = None


@router.get("/courses/{course_id}", include_in_schema=False)
def get_course(course_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_service.get_course(db, course_id)


@router.post("/courses/{course_id}/validate-for-publishing", include_in_schema=False)
def validate_for_publishing(
    course_id: UUID,
    payload: ValidateRequest,
    db: Session = Depends(get_db),
) -> dict:
    return internal_service.validate_for_publishing(db, course_id, payload.actor_user_id)


@router.post(
    "/courses/{course_id}/content-snapshot",
    include_in_schema=False,
    status_code=status.HTTP_201_CREATED,
)
def create_content_snapshot(course_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_service.create_content_snapshot(db, course_id)


@router.patch("/courses/{course_id}/finalize-publication", include_in_schema=False)
def finalize_publication(
    course_id: UUID,
    payload: FinalizeRequest,
    db: Session = Depends(get_db),
) -> dict:
    return internal_service.finalize_publication(db, course_id, payload.ok, payload.reason)


@router.get("/course-content-versions/{version_id}", include_in_schema=False)
def get_content_version(version_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_service.get_content_version(db, version_id)


@router.patch("/course-content-versions/{version_id}/mark-processed", include_in_schema=False)
def mark_content_processed(version_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_service.mark_content_processed(db, version_id)


@router.post(
    "/courses/{course_id}/chunks",
    include_in_schema=False,
    status_code=status.HTTP_201_CREATED,
)
def create_chunks(
    course_id: UUID,
    chunks: list[ContentChunkCreate],
    db: Session = Depends(get_db),
) -> list[ContentChunkRead]:
    return internal_service.create_chunks(db, course_id, chunks)


@router.get("/courses/{course_id}/chunks", include_in_schema=False)
def get_chunks(course_id: UUID, db: Session = Depends(get_db)) -> list[ContentChunkRead]:
    return internal_service.get_chunks_by_course(db, course_id)


@router.patch("/contents/{content_id}/mark-ready", include_in_schema=False)
def mark_content_ready(content_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_service.mark_content_ready(db, content_id)
