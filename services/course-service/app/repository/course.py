from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course


def get_by_id(db: Session, course_id: UUID) -> Course | None:
    return db.scalar(select(Course).where(Course.id == course_id))


def get_all(db: Session) -> list[Course]:
    return list(db.scalars(select(Course).order_by(Course.created_at.desc())).all())


def create(db: Session, **fields) -> Course:
    course = Course(**fields)
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


def update(db: Session, course: Course, changes: dict) -> Course:
    for field, value in changes.items():
        setattr(course, field, value)
    db.commit()
    db.refresh(course)
    return course


def delete(db: Session, course: Course) -> None:
    db.delete(course)
    db.commit()
