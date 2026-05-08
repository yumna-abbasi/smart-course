from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_instructor_or_admin
from app.core.database import get_db
from app.models import Course, Module, User, UserRole
from app.schemas import ModuleCreate, ModuleRead, ModuleUpdate

router = APIRouter(prefix="/modules", tags=["modules"])


# Fetch a module by id and raise 404 when it does not exist.
def _get_module_or_404(db: Session, module_id: UUID) -> Module:
    module = db.scalar(select(Module).where(Module.id == module_id))
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")
    return module


# Validate that the referenced course exists.
def _ensure_course_exists(db: Session, course_id: UUID) -> None:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid course_id: course not found",
        )


# Enforce module write access against parent course ownership.
def _ensure_can_write_course(db: Session, current_user: User, course_id: UUID) -> None:
    if current_user.role == UserRole.admin:
        return
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only modify modules for your own courses",
        )


# Return all modules ordered by newest first.
@router.get("", response_model=List[ModuleRead])
def get_modules(db: Session = Depends(get_db)) -> List[Module]:
    return list(db.scalars(select(Module).order_by(Module.created_at.desc())).all())


# Create a module after course existence and RBAC checks.
@router.post("", response_model=ModuleRead, status_code=status.HTTP_201_CREATED)
def create_module(
    payload: ModuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Module:
    _ensure_course_exists(db, payload.course_id)
    _ensure_can_write_course(db, current_user, payload.course_id)
    module = Module(**payload.model_dump())
    db.add(module)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A module with this order_index already exists for the course",
        )
    db.refresh(module)
    return module


# Return one module by UUID.
@router.get("/{module_id}", response_model=ModuleRead)
def get_module_by_id(module_id: UUID, db: Session = Depends(get_db)) -> Module:
    return _get_module_or_404(db, module_id)


# Update mutable fields on an existing module.
@router.put("/{module_id}", response_model=ModuleRead)
def update_module(
    module_id: UUID,
    payload: ModuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Module:
    module = _get_module_or_404(db, module_id)
    _ensure_can_write_course(db, current_user, module.course_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(module, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A module with this order_index already exists for the course",
        )
    db.refresh(module)
    return module


# Delete a module by UUID when the actor is authorized.
@router.delete("/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_module(
    module_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Response:
    module = _get_module_or_404(db, module_id)
    _ensure_can_write_course(db, current_user, module.course_id)
    db.delete(module)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
