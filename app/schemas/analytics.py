from datetime import date, datetime  # Import date/datetime types used by analytics response models.
from uuid import UUID  # Import UUID type for identifier fields in analytics responses.

from pydantic import BaseModel, ConfigDict  # Import Pydantic base/config helpers for response schemas.


class AnalyticsCountRead(BaseModel):  # Define simple numeric metric response model.
    model_config = ConfigDict(extra="forbid")  # Forbid unexpected fields in serialized responses.

    value: int  # Carry integer metric value in a consistent envelope.


class NewEnrollmentOverTimePointRead(BaseModel):  # Define timeseries point model for new enrollments.
    model_config = ConfigDict(extra="forbid")  # Forbid unexpected fields in serialized responses.

    date: date  # Carry calendar date bucket.
    count: int  # Carry enrollment count for the date bucket.


class PopularCourseRead(BaseModel):  # Define model for most-popular course ranking rows.
    model_config = ConfigDict(extra="forbid")  # Forbid unexpected fields in serialized responses.

    course_id: UUID  # Carry course identifier.
    course_title: str | None  # Carry optional course title when course row exists.
    enrollments: int  # Carry enrollment count used for ranking.


class CourseCompletionRateRead(BaseModel):  # Define aggregate course completion-rate response model.
    model_config = ConfigDict(extra="forbid")  # Forbid unexpected fields in serialized responses.

    total_enrollments: int  # Carry total enrollments included in completion-rate denominator.
    total_completions: int  # Carry total completions included in completion-rate numerator.
    completion_rate_percentage: float  # Carry completion rate as percentage value.


class FailedEventRead(BaseModel):  # Define model for failed analytics event log rows.
    model_config = ConfigDict(from_attributes=True)  # Allow ORM object serialization directly.

    id: UUID  # Carry failed-event row identifier.
    kafka_topic: str  # Carry Kafka topic where failure occurred.
    kafka_offset: str  # Carry Kafka offset associated with failure.
    error_type: str  # Carry captured exception class/type.
    error_message: str  # Carry captured exception message.
    raw_payload: dict | None  # Carry raw failed payload for diagnosis/replay.
    retry_count: int  # Carry retry count recorded by consumer.
    resolved: bool  # Carry resolution status flag.
    failed_at: datetime  # Carry failure timestamp.
