from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.user_service_client import create_user_profile, delete_user_profile
from app.core.auth import require_admin
from app.core.database import get_db
from app.core.security import hash_password
from app.models import Identity
from app.schemas import AdminUserCreate, AdminUserUpdate, IdentityRead

router = APIRouter(prefix="/auth/admin", tags=["admin"])


def _get_identity_or_404(db: Session, user_id: UUID) -> Identity:
    identity = db.scalar(select(Identity).where(Identity.id == user_id))
    if identity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return identity


@router.post("/users", response_model=IdentityRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Identity:
    identity = Identity(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(identity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    db.refresh(identity)
    background_tasks.add_task(
        create_user_profile,
        str(identity.id),
        identity.email,
        identity.role.value,
    )
    return identity


@router.put("/users/{user_id}", response_model=IdentityRead)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Identity:
    identity = _get_identity_or_404(db, user_id)
    changes = payload.model_dump(exclude_unset=True)
    password = changes.pop("password", None)
    if password is not None:
        identity.hashed_password = hash_password(password)
    for field, value in changes.items():
        setattr(identity, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    db.refresh(identity)
    return identity


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Response:
    identity = _get_identity_or_404(db, user_id)
    db.delete(identity)
    db.commit()
    background_tasks.add_task(delete_user_profile, str(user_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
