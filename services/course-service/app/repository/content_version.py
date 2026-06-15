from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CourseContentVersion


def get_by_id(db: Session, version_id: UUID) -> CourseContentVersion | None:
    return db.get(CourseContentVersion, version_id)


def get_max_version_number(db: Session, course_id: UUID) -> int:
    return db.scalar(
        select(func.max(CourseContentVersion.version_number)).where(
            CourseContentVersion.course_id == course_id
        )
    ) or 0


def create(db: Session, course_id: UUID, version_number: int, content_snapshot: dict) -> CourseContentVersion:
    version = CourseContentVersion(
        course_id=course_id,
        version_number=version_number,
        content_snapshot=content_snapshot,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version
