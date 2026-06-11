from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.models import AdminProfile, BaseProfile, InstructorProfile, StudentProfile
from app.schemas import (
    AdminProfileRead,
    AdminProfileUpdate,
    BaseProfileRead,
    InstructorProfileRead,
    InstructorProfileUpdate,
    StudentProfileRead,
    StudentProfileUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])


def _get_profile_or_404(db: Session, user_id: UUID) -> BaseProfile:
    profile = db.get(BaseProfile, user_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return profile


def _ensure_self_or_admin(actor: CurrentUser, target_user_id: UUID) -> None:
    if actor.id == target_user_id or actor.role == "admin":
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


@router.get("/{user_id}", response_model=BaseProfileRead)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> BaseProfile:
    _ensure_self_or_admin(current_user, user_id)
    return _get_profile_or_404(db, user_id)


@router.get("/{user_id}/profile")
def get_user_profile(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Any:
    _ensure_self_or_admin(current_user, user_id)
    profile = _get_profile_or_404(db, user_id)

    if profile.role == "student":
        sp = profile.student_profile
        return StudentProfileRead(
            user_id=profile.user_id,
            email=profile.email,
            role=profile.role,
            full_name=profile.full_name,
            avatar_url=profile.avatar_url,
            is_verified=profile.is_verified,
            bio=sp.bio if sp else None,
            learning_goals=sp.learning_goals if sp else None,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )
    elif profile.role == "instructor":
        ip = profile.instructor_profile
        return InstructorProfileRead(
            user_id=profile.user_id,
            email=profile.email,
            role=profile.role,
            full_name=profile.full_name,
            avatar_url=profile.avatar_url,
            is_verified=profile.is_verified,
            bio=ip.bio if ip else None,
            title=ip.title if ip else None,
            expertise_areas=ip.expertise_areas if ip else None,
            linkedin_url=ip.linkedin_url if ip else None,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )
    else:
        ap = profile.admin_profile
        return AdminProfileRead(
            user_id=profile.user_id,
            email=profile.email,
            role=profile.role,
            full_name=profile.full_name,
            avatar_url=profile.avatar_url,
            is_verified=profile.is_verified,
            department=ap.department if ap else None,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )


@router.put("/{user_id}/profile")
def update_user_profile(
    user_id: UUID,
    payload: StudentProfileUpdate | InstructorProfileUpdate | AdminProfileUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Any:
    _ensure_self_or_admin(current_user, user_id)
    profile = _get_profile_or_404(db, user_id)

    changes = payload.model_dump(exclude_unset=True)
    base_fields = {"full_name", "avatar_url"}
    for field, value in changes.items():
        if field in base_fields:
            setattr(profile, field, value)

    role_fields = {k: v for k, v in changes.items() if k not in base_fields}
    if role_fields:
        if profile.role == "student":
            if profile.student_profile is None:
                profile.student_profile = StudentProfile(user_id=profile.user_id)
                db.add(profile.student_profile)
            for field, value in role_fields.items():
                setattr(profile.student_profile, field, value)
        elif profile.role == "instructor":
            if profile.instructor_profile is None:
                profile.instructor_profile = InstructorProfile(user_id=profile.user_id)
                db.add(profile.instructor_profile)
            for field, value in role_fields.items():
                setattr(profile.instructor_profile, field, value)
        elif profile.role == "admin":
            if profile.admin_profile is None:
                profile.admin_profile = AdminProfile(user_id=profile.user_id)
                db.add(profile.admin_profile)
            for field, value in role_fields.items():
                setattr(profile.admin_profile, field, value)

    db.commit()
    db.refresh(profile)
    return get_user_profile(user_id, db, current_user)
