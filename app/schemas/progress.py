from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enrollment import EnrollmentStatus


class ProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    enrollment_id: UUID
    student_id: UUID
    course_id: UUID
    status: EnrollmentStatus
    completion_percentage: float
    started_at: datetime | None
    completed_at: datetime | None


class ProgressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completion_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    status: EnrollmentStatus | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
