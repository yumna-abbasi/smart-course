from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.repository import identity as identity_repo

router = APIRouter(prefix="/internal", include_in_schema=False)


@router.get("/auth/users/{user_id}")
def get_identity_internal(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Unauthenticated internal endpoint for service-to-service identity lookups."""
    identity = identity_repo.get_by_id(db, user_id)
    if identity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Identity not found")
    return {
        "id": str(identity.id),
        "email": identity.email,
        "role": identity.role.value,
        "is_active": identity.is_active,
    }
