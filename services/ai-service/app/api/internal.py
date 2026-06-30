import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.service import indexing as indexing_service

router = APIRouter(prefix="/internal", tags=["internal"])
logger = logging.getLogger(__name__)


@router.post("/ai/courses/{course_id}/index", include_in_schema=False)
def trigger_indexing(course_id: UUID) -> dict:
    try:
        total = indexing_service.index_course(str(course_id))
        return {"course_id": str(course_id), "chunks_indexed": total}
    except Exception:
        logger.exception("Manual indexing failed for course_id=%s", course_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Indexing failed")
