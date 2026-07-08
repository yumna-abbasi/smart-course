from typing import Annotated, List
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_instructor_or_admin
from app.core.database import get_db
from app.models import Lesson
from app.schemas import LessonRead
from app.service import lesson as lesson_service

router = APIRouter(prefix="/lessons", tags=["lessons"])


@router.get("", response_model=List[LessonRead])
def get_lessons(db: Session = Depends(get_db)) -> List[Lesson]:
    return lesson_service.get_all(db)


@router.post("", response_model=LessonRead, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    course_id: UUID = Form(..., examples=[""]),
    module_id: UUID = Form(..., examples=[""]),
    title: str = Form(..., examples=[""]),
    order_index: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Lesson:
    return await lesson_service.create(db, course_id, module_id, title, order_index, file, current_user)


@router.get("/{lesson_id}", response_model=LessonRead)
def get_lesson_by_id(lesson_id: UUID, db: Session = Depends(get_db)) -> Lesson:
    return lesson_service.get_by_id(db, lesson_id)


@router.put("/{lesson_id}", response_model=LessonRead)
async def update_lesson(
    lesson_id: UUID,
    course_id: UUID | None = Form(default=None, examples=[""]),
    module_id: UUID | None = Form(default=None, examples=[""]),
    title: str | None = Form(default=None, examples=[""]),
    order_index: int | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Lesson:
    return await lesson_service.update(db, lesson_id, course_id, module_id, title, order_index, file, current_user)


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    lesson_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Response:
    await lesson_service.delete(db, lesson_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
