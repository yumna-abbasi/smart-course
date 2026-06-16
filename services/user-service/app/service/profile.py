from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.models import BaseProfile
from app.repository import profile as profile_repo
from app.schemas import (
    AdminProfileRead,
    AdminProfileUpdate,
    BaseProfileRead,
    InstructorProfileRead,
    InstructorProfileUpdate,
    StudentProfileRead,
    StudentProfileUpdate,
)


def _ensure_self_or_admin(actor: CurrentUser, target_user_id: UUID) -> None:
    if actor.id == target_user_id or actor.role == "admin":
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


def _get_or_404(db: Session, user_id: UUID) -> BaseProfile:
    profile = profile_repo.get_by_id(db, user_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return profile


def _build_profile_read(profile: BaseProfile) -> Any:
    if profile.role == "student":
        sp = profile.student_profile
        return StudentProfileRead(
            user_id=profile.user_id, email=profile.email, role=profile.role,
            full_name=profile.full_name, avatar_url=profile.avatar_url, is_verified=profile.is_verified,
            bio=sp.bio if sp else None, learning_goals=sp.learning_goals if sp else None,
            created_at=profile.created_at, updated_at=profile.updated_at,
        )
    elif profile.role == "instructor":
        ip = profile.instructor_profile
        return InstructorProfileRead(
            user_id=profile.user_id, email=profile.email, role=profile.role,
            full_name=profile.full_name, avatar_url=profile.avatar_url, is_verified=profile.is_verified,
            bio=ip.bio if ip else None, title=ip.title if ip else None,
            expertise_areas=ip.expertise_areas if ip else None, linkedin_url=ip.linkedin_url if ip else None,
            created_at=profile.created_at, updated_at=profile.updated_at,
        )
    else:
        ap = profile.admin_profile
        return AdminProfileRead(
            user_id=profile.user_id, email=profile.email, role=profile.role,
            full_name=profile.full_name, avatar_url=profile.avatar_url, is_verified=profile.is_verified,
            department=ap.department if ap else None,
            created_at=profile.created_at, updated_at=profile.updated_at,
        )


def get_user(db: Session, user_id: UUID, current_user: CurrentUser) -> BaseProfile:
    _ensure_self_or_admin(current_user, user_id)
    return _get_or_404(db, user_id)


def get_user_profile(db: Session, user_id: UUID, current_user: CurrentUser) -> Any:
    _ensure_self_or_admin(current_user, user_id)
    return _build_profile_read(_get_or_404(db, user_id))


def update_user_profile(
    db: Session,
    user_id: UUID,
    payload: StudentProfileUpdate | InstructorProfileUpdate | AdminProfileUpdate,
    current_user: CurrentUser,
) -> Any:
    _ensure_self_or_admin(current_user, user_id)
    profile = _get_or_404(db, user_id)

    changes = payload.model_dump(exclude_unset=True)
    base_fields = {"full_name", "avatar_url"}
    base_changes = {k: v for k, v in changes.items() if k in base_fields}
    role_fields = {k: v for k, v in changes.items() if k not in base_fields}

    if base_changes:
        profile_repo.update_base(db, profile, base_changes)
    if role_fields:
        profile_repo.update_role_profile(db, profile, role_fields)

    return _build_profile_read(profile)


def get_user_internal(db: Session, user_id: UUID) -> dict:
    profile = profile_repo.get_by_id(db, user_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "id": str(profile.user_id),
        "email": profile.email,
        "full_name": profile.full_name,
        "role": profile.role,
    }


def create_profile(db: Session, user_id: UUID, email: str, role: str) -> dict:
    existing = profile_repo.get_by_id(db, user_id)
    if existing is not None:
        return {"user_id": str(existing.user_id)}
    profile = profile_repo.create(db, user_id, email, role)
    return {"user_id": str(profile.user_id)}


def delete_profile(db: Session, user_id: UUID) -> None:
    profile = profile_repo.get_by_id(db, user_id)
    if profile is not None:
        profile_repo.delete(db, profile)
