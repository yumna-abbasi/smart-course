from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LearnerProgress


def get_by_id(db: Session, progress_id: UUID) -> LearnerProgress | None:
    return db.get(LearnerProgress, progress_id)


def get_by_student_course(db: Session, student_id: UUID, course_id: UUID) -> LearnerProgress | None:
    return db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == student_id,
            LearnerProgress.course_id == course_id,
        )
    )


def update(db: Session, progress: LearnerProgress, changes: dict) -> LearnerProgress:
    for field, value in changes.items():
        setattr(progress, field, value)
    db.commit()
    db.refresh(progress)
    return progress
