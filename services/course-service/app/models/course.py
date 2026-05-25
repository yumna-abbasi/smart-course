import enum
import uuid

from sqlalchemy import (
    BIGINT,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

_SCHEMA = "courses"


class CourseStatus(str, enum.Enum):
    draft = "draft"
    publishing = "publishing"
    published = "published"
    archived = "archived"
    failed = "failed"


class PublishingJobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


class ContentProcessingStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Cross-service reference to users.users.id; intentionally not a FK.
    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[CourseStatus] = mapped_column(
        Enum(CourseStatus, name="course_status", schema=_SCHEMA),
        nullable=False,
        default=CourseStatus.draft,
    )
    thumbnail_s3_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    max_enrollments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_prerequisites: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    published_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    publish_failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    modules: Mapped[list["Module"]] = relationship(back_populates="course", cascade="all, delete-orphan")
    publishing_jobs: Mapped[list["PublishingJob"]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
    )
    content_versions: Mapped[list["CourseContentVersion"]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
    )
    prerequisites: Mapped[list["CoursePrerequisite"]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        foreign_keys="CoursePrerequisite.course_id",
    )
    required_by: Mapped[list["CoursePrerequisite"]] = relationship(
        back_populates="required_course",
        cascade="all, delete-orphan",
        foreign_keys="CoursePrerequisite.required_course_id",
    )
    # Cross-service relationships (enrollments, learner_progresses, certificates,
    # eligibility_checks) are removed — those tables live in separate services.


class Module(Base):
    __tablename__ = "modules"
    __table_args__ = (
        UniqueConstraint("course_id", "order_index", name="uq_modules_course_order"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    course: Mapped[Course] = relationship(back_populates="modules")
    lessons: Mapped[list["Lesson"]] = relationship(back_populates="module", cascade="all, delete-orphan")


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        UniqueConstraint("module_id", "order_index", name="uq_lessons_module_order"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    module_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.modules.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    module: Mapped[Module] = relationship(back_populates="lessons")
    contents: Mapped[list["Content"]] = relationship(back_populates="lesson", cascade="all, delete-orphan")
    # Cross-service relationships (lesson_completions, quiz_attempts) removed.


class Content(Base):
    __tablename__ = "contents"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    s3_bucket: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_key: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    processing_status: Mapped[ContentProcessingStatus] = mapped_column(
        Enum(ContentProcessingStatus, name="content_processing_status", schema=_SCHEMA),
        nullable=False,
        default=ContentProcessingStatus.pending,
    )
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    lesson: Mapped[Lesson] = relationship(back_populates="contents")
    chunks: Mapped[list["ContentChunk"]] = relationship(back_populates="asset", cascade="all, delete-orphan")


class ContentChunk(Base):
    __tablename__ = "content_chunks"
    __table_args__ = (
        UniqueConstraint("asset_id", "chunk_index", name="uq_content_chunks_asset_chunk"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.contents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(Float), nullable=True)
    chunk_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    asset: Mapped[Content] = relationship(back_populates="chunks")


class PublishingJob(Base):
    __tablename__ = "publishing_jobs"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    temporal_workflow_id: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[PublishingJobStatus] = mapped_column(
        Enum(PublishingJobStatus, name="publishing_job_status", schema=_SCHEMA),
        nullable=False,
        default=PublishingJobStatus.queued,
    )
    error_details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)

    course: Mapped[Course] = relationship(back_populates="publishing_jobs")


class CourseContentVersion(Base):
    __tablename__ = "course_content_versions"
    __table_args__ = (
        UniqueConstraint(
            "course_id",
            "version_number",
            name="uq_course_content_versions_course_version",
        ),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    course: Mapped[Course] = relationship(back_populates="content_versions")


class CoursePrerequisite(Base):
    __tablename__ = "course_prerequisites"
    __table_args__ = (
        UniqueConstraint(
            "course_id",
            "required_course_id",
            name="uq_course_prerequisites_course_required",
        ),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    required_course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.courses.id", ondelete="CASCADE"),
        nullable=False,
    )

    course: Mapped[Course] = relationship(
        back_populates="prerequisites",
        foreign_keys=[course_id],
    )
    required_course: Mapped[Course] = relationship(
        back_populates="required_by",
        foreign_keys=[required_course_id],
    )
