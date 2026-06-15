from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_instructor_or_admin
from app.core.database import get_db
from app.models import Course
from app.schemas import CourseCreate, CourseRead, CourseUpdate
from app.service import course as course_service

router = APIRouter(prefix="/courses", tags=["courses"])


@router.get("", response_model=List[CourseRead])
def get_courses(db: Session = Depends(get_db)) -> List[Course]:
    return course_service.get_all(db)


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    return course_service.create(db, payload, current_user)


@router.get("/{course_id}", response_model=CourseRead)
def get_course_by_id(course_id: UUID, db: Session = Depends(get_db)) -> Course:
    return course_service.get_by_id(db, course_id)


@router.put("/{course_id}", response_model=CourseRead)
def update_course(
    course_id: UUID,
    payload: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    return course_service.update(db, course_id, payload, current_user)


@router.post("/{course_id}/publish", response_model=CourseRead)
async def publish_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    return await course_service.publish(db, course_id, current_user)


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Response:
    course_service.delete(db, course_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
