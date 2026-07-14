from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AskRequest(BaseModel):
    question: str


class SourceChunk(BaseModel):
    chunk_text: str
    lesson_id: str | None
    module_id: str | None
    score: float


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]


class GenerateRequest(BaseModel):
    module_id: str | None = None
    num_questions: int = 5


class AIInteractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    course_id: UUID
    interaction_type: str
    question: str | None
    was_answered: bool
    tokens_used: int | None
    created_at: datetime
