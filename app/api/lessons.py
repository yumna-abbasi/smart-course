from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Course, Lesson, Module
from app.schemas import LessonCreate, LessonRead, LessonUpdate

router = APIRouter(prefix="/lessons", tags=["lessons"])


def _get_lesson_or_404(db: Session, lesson_id: UUID) -> Lesson:
    lesson = db.scalar(select(Lesson).where(Lesson.id == lesson_id))
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


def _ensure_course_and_module_match(db: Session, course_id: UUID, module_id: UUID) -> None:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid course_id: course not found",
        )

    module = db.get(Module, module_id)
    if module is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid module_id: module not found",
        )

    if module.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id does not belong to the provided course_id",
        )


@router.get("", response_model=List[LessonRead])
def get_lessons(db: Session = Depends(get_db)) -> List[Lesson]:
    return list(db.scalars(select(Lesson).order_by(Lesson.created_at.desc())).all())


@router.post("", response_model=LessonRead, status_code=status.HTTP_201_CREATED)
def create_lesson(payload: LessonCreate, db: Session = Depends(get_db)) -> Lesson:
    _ensure_course_and_module_match(db, payload.course_id, payload.module_id)
    lesson = Lesson(
        module_id=payload.module_id,
        title=payload.title,
        order_index=payload.order_index,
    )
    db.add(lesson)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    return lesson


@router.get("/{lesson_id}", response_model=LessonRead)
def get_lesson_by_id(lesson_id: UUID, db: Session = Depends(get_db)) -> Lesson:
    return _get_lesson_or_404(db, lesson_id)


@router.put("/{lesson_id}", response_model=LessonRead)
def update_lesson(lesson_id: UUID, payload: LessonUpdate, db: Session = Depends(get_db)) -> Lesson:
    lesson = _get_lesson_or_404(db, lesson_id)
    changes = payload.model_dump(exclude_unset=True)

    course_id = changes.pop("course_id", None)
    module_id = changes.pop("module_id", None)
    if (course_id is None) ^ (module_id is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="course_id and module_id must be provided together when changing module",
        )
    if course_id is not None and module_id is not None:
        _ensure_course_and_module_match(db, course_id, module_id)
        lesson.module_id = module_id

    for field, value in changes.items():
        setattr(lesson, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    return lesson


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lesson(lesson_id: UUID, db: Session = Depends(get_db)) -> Response:
    lesson = _get_lesson_or_404(db, lesson_id)
    db.delete(lesson)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
