from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Course, User
from app.schemas import CourseCreate, CourseRead, CourseUpdate

router = APIRouter(prefix="/courses", tags=["courses"])


def _get_course_or_404(db: Session, course_id: UUID) -> Course:
    course = db.scalar(select(Course).where(Course.id == course_id))
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return course


def _ensure_instructor_exists(db: Session, instructor_id: UUID) -> None:
    user = db.get(User, instructor_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid instructor_id: user not found",
        )


@router.get("", response_model=List[CourseRead])
def get_courses(db: Session = Depends(get_db)) -> List[Course]:
    return list(db.scalars(select(Course).order_by(Course.created_at.desc())).all())


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, db: Session = Depends(get_db)) -> Course:
    _ensure_instructor_exists(db, payload.instructor_id)
    course = Course(**payload.model_dump())
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


@router.get("/{course_id}", response_model=CourseRead)
def get_course_by_id(course_id: UUID, db: Session = Depends(get_db)) -> Course:
    return _get_course_or_404(db, course_id)


@router.put("/{course_id}", response_model=CourseRead)
def update_course(course_id: UUID, payload: CourseUpdate, db: Session = Depends(get_db)) -> Course:
    course = _get_course_or_404(db, course_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(course, field, value)

    db.commit()
    db.refresh(course)
    return course


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: UUID, db: Session = Depends(get_db)) -> Response:
    course = _get_course_or_404(db, course_id)
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
