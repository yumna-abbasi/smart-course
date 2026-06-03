from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User

router = APIRouter(prefix="/internal", include_in_schema=False)


@router.get("/users/{user_id}")
def get_user_internal(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Unauthenticated internal endpoint for service-to-service user lookups."""
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.value,
    }
