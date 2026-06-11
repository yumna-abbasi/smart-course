from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AdminProfile, BaseProfile, InstructorProfile, StudentProfile

router = APIRouter(prefix="/internal", include_in_schema=False)


class ProfileCreate(BaseModel):
    user_id: UUID
    email: str
    role: str


@router.get("/users/{user_id}")
def get_user_internal(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Service-to-service user lookup — returns cached identity + profile data."""
    profile = db.get(BaseProfile, user_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "id": str(profile.user_id),
        "email": profile.email,
        "full_name": profile.full_name,
        "role": profile.role,
    }


@router.post("/profiles", status_code=status.HTTP_201_CREATED)
def create_profile(payload: ProfileCreate, db: Session = Depends(get_db)) -> dict:
    """Called by auth-service after identity creation to initialise the user profile."""
    existing = db.get(BaseProfile, payload.user_id)
    if existing is not None:
        return {"user_id": str(existing.user_id)}  # idempotent

    profile = BaseProfile(
        user_id=payload.user_id,
        email=payload.email,
        full_name="",
    )
    db.add(profile)

    if payload.role == "student":
        db.add(StudentProfile(user_id=payload.user_id))
    elif payload.role == "instructor":
        db.add(InstructorProfile(user_id=payload.user_id))
    elif payload.role == "admin":
        db.add(AdminProfile(user_id=payload.user_id))

    db.commit()
    return {"user_id": str(profile.user_id)}


@router.delete("/profiles/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(user_id: UUID, db: Session = Depends(get_db)) -> Response:
    """Called by auth-service after identity deletion to remove the user profile."""
    profile = db.get(BaseProfile, user_id)
    if profile is not None:
        db.delete(profile)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
