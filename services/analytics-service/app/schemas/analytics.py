from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AnalyticsCountRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: int


class NewEnrollmentOverTimePointRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    count: int


class PopularCourseRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    enrollments: int


class CourseCompletionRateRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_enrollments: int
    total_completions: int
    completion_rate_percentage: float


class AIInteractionUsageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID | None
    total_interactions: int
    total_qa: int
    total_answered: int
    total_generation: int
    breakdown: dict[str, int]


class FailedEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kafka_topic: str
    kafka_offset: str
    error_type: str
    error_message: str
    raw_payload: dict | None
    retry_count: int
    resolved: bool
    failed_at: datetime
