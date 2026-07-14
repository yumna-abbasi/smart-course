import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.auth import CurrentUser, get_current_user
from app.core.database import SessionLocal
from app.models.interaction import AIInteraction
from app.schemas.ai import AskRequest, AskResponse
from app.service import qa as qa_service
from app.clients.kafka_producer import publish_domain_event
from smartcourse_shared.events import AI_INTERACTION_LOGGED

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger(__name__)


@router.post("/courses/{course_id}/ask", response_model=AskResponse)
def ask_question(
    course_id: UUID,
    body: AskRequest,
    user: CurrentUser = Depends(get_current_user),
) -> AskResponse:
    try:
        result = qa_service.answer_question(str(course_id), body.question)
    except Exception:
        logger.exception("Q&A failed for course_id=%s", course_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI service error")

    was_answered = bool(result.sources)

    db = SessionLocal()
    try:
        db.add(AIInteraction(
            user_id=user.id,
            course_id=course_id,
            interaction_type="qa",
            question=body.question,
            was_answered=was_answered,
        ))
        db.commit()
    finally:
        db.close()

    asyncio.create_task(publish_domain_event(
        AI_INTERACTION_LOGGED,
        {
            "user_id": str(user.id),
            "course_id": str(course_id),
            "interaction_type": "qa",
            "was_answered": was_answered,
            "occurred_at": datetime.now(UTC).isoformat(),
        },
        key=str(course_id),
    ))

    return result
