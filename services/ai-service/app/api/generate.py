import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.core.auth import CurrentUser, require_instructor_or_admin
from app.schemas.ai import GenerateRequest
from app.service import generate as generate_service

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger(__name__)

_VALID_TYPES = {"summary", "quiz", "objectives"}


@router.post("/courses/{course_id}/generate/{generation_type}")
async def generate_content(
    course_id: UUID,
    generation_type: str,
    body: GenerateRequest,
    user: CurrentUser = Depends(require_instructor_or_admin),
) -> StreamingResponse:
    if generation_type not in _VALID_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"generation_type must be one of: {', '.join(sorted(_VALID_TYPES))}",
        )

    async def token_stream():
        try:
            async for token in generate_service.stream_generation(
                course_id=str(course_id),
                generation_type=generation_type,
                module_id=body.module_id,
                num_questions=body.num_questions,
            ):
                if token:
                    yield f"data: {token}\n\n"
        except Exception:
            logger.exception("Generation stream failed for course_id=%s type=%s", course_id, generation_type)
            yield "data: [ERROR] Generation failed.\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(token_stream(), media_type="text/event-stream")
