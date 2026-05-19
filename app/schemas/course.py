from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.course import (
    ContentProcessingStatus,
    CourseStatus,
    PublishingJobStatus,
)


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instructor_id: UUID
    title: str
    description: str | None
    status: CourseStatus
    thumbnail_s3_key: str | None
    max_enrollments: int | None
    has_prerequisites: bool
    published_at: datetime | None
    publish_failure_reason: str | None  # Surface latest publishing failure reason in API response.
    created_at: datetime
    updated_at: datetime


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructor_id: UUID
    title: str
    description: str | None = None
    status: CourseStatus = CourseStatus.draft
    thumbnail_s3_key: str | None = None
    max_enrollments: int | None = None
    has_prerequisites: bool = False


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    description: str | None = None
    status: CourseStatus | None = None
    thumbnail_s3_key: str | None = None
    max_enrollments: int | None = None
    has_prerequisites: bool | None = None


class ModuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    title: str
    order_index: int
    created_at: datetime


class ModuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    title: str
    order_index: int


class ModuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    order_index: int | None = None


class LessonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    module_id: UUID
    title: str
    order_index: int
    created_at: datetime


class LessonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    module_id: UUID
    title: str
    order_index: int


class LessonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID | None = None
    module_id: UUID | None = None
    title: str | None = None
    order_index: int | None = None


class ContentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lesson_id: UUID
    s3_bucket: str
    s3_key: str
    mime_type: str | None
    file_size_bytes: int | None
    processing_status: ContentProcessingStatus
    created_at: datetime


class ContentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesson_id: UUID
    s3_bucket: str
    s3_key: str
    mime_type: str | None = None
    file_size_bytes: int | None = None
    processing_status: ContentProcessingStatus = ContentProcessingStatus.pending


class ContentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    s3_bucket: str | None = None
    s3_key: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    processing_status: ContentProcessingStatus | None = None


class ContentChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    chunk_index: int
    chunk_text: str
    embedding: list[float] | None
    chunk_metadata: dict | None
    created_at: datetime


class ContentChunkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    chunk_index: int
    chunk_text: str
    embedding: list[float] | None = None
    chunk_metadata: dict | None = None


class ContentChunkUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_index: int | None = None
    chunk_text: str | None = None
    embedding: list[float] | None = None
    chunk_metadata: dict | None = None


class PublishingJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    temporal_workflow_id: str
    status: PublishingJobStatus
    error_details: dict | None
    started_at: datetime | None
    completed_at: datetime | None


class PublishingJobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    temporal_workflow_id: str
    status: PublishingJobStatus = PublishingJobStatus.queued
    error_details: dict | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class PublishingJobUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: PublishingJobStatus | None = None
    error_details: dict | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class CoursePrerequisiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    required_course_id: UUID


class CoursePrerequisiteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    required_course_id: UUID
