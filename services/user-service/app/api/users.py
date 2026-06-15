from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.models import BaseProfile
from app.schemas import (
    AdminProfileUpdate,
    BaseProfileRead,
    InstructorProfileUpdate,
    StudentProfileUpdate,
)
from app.service import profile as profile_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{user_id}", response_model=BaseProfileRead)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> BaseProfile:
    return profile_service.get_user(db, user_id, current_user)


@router.get("/{user_id}/profile")
def get_user_profile(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Any:
    return profile_service.get_user_profile(db, user_id, current_user)


@router.put("/{user_id}/profile")
def update_user_profile(
    user_id: UUID,
    payload: StudentProfileUpdate | InstructorProfileUpdate | AdminProfileUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Any:
    return profile_service.update_user_profile(db, user_id, payload, current_user)
