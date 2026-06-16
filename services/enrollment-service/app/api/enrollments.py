from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, get_current_user, require_instructor_or_admin
from app.core.database import get_db
from app.models import Enrollment
from app.schemas import EnrollmentCreate, EnrollmentRead
from app.service import enrollment as enrollment_service

router = APIRouter(tags=["enrollments"])


@router.post("/enrollments", response_model=EnrollmentRead, status_code=status.HTTP_201_CREATED)
async def create_enrollment(
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Enrollment:
    return await enrollment_service.create_enrollment(db, payload, current_user)


@router.put("/enrollments/{enrollment_id}/cancel", response_model=EnrollmentRead)
async def cancel_enrollment(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Enrollment:
    return await enrollment_service.cancel_enrollment(db, enrollment_id, current_user)


@router.get("/enrollments", response_model=List[EnrollmentRead])
def get_enrollments(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    return enrollment_service.get_all(db)


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentRead)
def get_enrollment_by_id(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Enrollment:
    return enrollment_service.get_enrollment(db, enrollment_id, current_user)


@router.get("/users/{student_id}/enrollments", response_model=List[EnrollmentRead])
def get_enrollments_for_student(
    student_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> List[Enrollment]:
    return enrollment_service.get_for_student(db, student_id, current_user)


@router.get("/courses/{course_id}/enrollments", response_model=List[EnrollmentRead])
def get_enrollments_for_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    return enrollment_service.get_for_course(db, course_id)


@router.get("/internal/enrollments/{enrollment_id}", response_model=EnrollmentRead, include_in_schema=False)
def get_enrollment_internal(enrollment_id: UUID, db: Session = Depends(get_db)) -> Enrollment:
    """Unauthenticated internal endpoint for service-to-service calls within the cluster."""
    return enrollment_service.get_internal(db, enrollment_id)
