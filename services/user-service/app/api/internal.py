from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.service import profile as profile_service

router = APIRouter(prefix="/internal", include_in_schema=False)


class ProfileCreate(BaseModel):
    user_id: UUID
    email: str
    role: str


@router.get("/users/{user_id}")
def get_user_internal(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Service-to-service user lookup — returns cached identity + profile data."""
    return profile_service.get_user_internal(db, user_id)


@router.post("/profiles", status_code=status.HTTP_201_CREATED)
def create_profile(payload: ProfileCreate, db: Session = Depends(get_db)) -> dict:
    """Called by auth-service after identity creation to initialise the user profile."""
    return profile_service.create_profile(db, payload.user_id, payload.email, payload.role)


@router.delete("/profiles/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(user_id: UUID, db: Session = Depends(get_db)) -> Response:
    """Called by auth-service after identity deletion to remove the user profile."""
    profile_service.delete_profile(db, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
