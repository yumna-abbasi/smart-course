from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, UserRole
from app.models import Module
from app.repository import course as course_repo
from app.repository import module as module_repo
from app.schemas import ModuleCreate, ModuleUpdate


def _ensure_can_write_course(db: Session, current_user: CurrentUser, course_id: UUID) -> None:
    if current_user.role == UserRole.admin:
        return
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only modify modules for your own courses",
        )


def get_all(db: Session) -> list[Module]:
    return module_repo.get_all(db)


def get_by_id(db: Session, module_id: UUID) -> Module:
    module = module_repo.get_by_id(db, module_id)
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")
    return module


def create(db: Session, payload: ModuleCreate, current_user: CurrentUser) -> Module:
    if course_repo.get_by_id(db, payload.course_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid course_id: course not found",
        )
    _ensure_can_write_course(db, current_user, payload.course_id)
    try:
        return module_repo.create(db, **payload.model_dump())
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A module with this order_index already exists for the course",
        )


def update(db: Session, module_id: UUID, payload: ModuleUpdate, current_user: CurrentUser) -> Module:
    module = module_repo.get_by_id(db, module_id)
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")
    _ensure_can_write_course(db, current_user, module.course_id)
    try:
        return module_repo.update(db, module, payload.model_dump(exclude_unset=True))
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A module with this order_index already exists for the course",
        )


def delete(db: Session, module_id: UUID, current_user: CurrentUser) -> None:
    module = module_repo.get_by_id(db, module_id)
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")
    _ensure_can_write_course(db, current_user, module.course_id)
    module_repo.delete(db, module)
