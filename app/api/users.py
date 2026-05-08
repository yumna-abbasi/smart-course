from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


# Fetch a user by id and raise 404 when not found.
def _get_user_or_404(db: Session, user_id: UUID) -> User:
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


# Allow action only for self or admin users.
def _ensure_self_or_admin(actor: User, target_user_id: UUID) -> None:
    if actor.id == target_user_id:
        return
    if actor.role == UserRole.admin:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


# Return all users ordered by newest first (admin only).
@router.get("", response_model=List[UserRead])
def get_users(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> List[User]:
    return list(db.scalars(select(User).order_by(User.created_at.desc())).all())


# Create a new user record (admin only).
@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> User:
    data = payload.model_dump()
    user = User(
        email=data["email"],
        hashed_password=hash_password(data["password"]),
        full_name=data["full_name"],
        role=data["role"],
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists")

    db.refresh(user)
    return user


# Return one user by UUID for self/admin.
@router.get("/{user_id}", response_model=UserRead)
def get_user_by_id(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    _ensure_self_or_admin(current_user, user_id)
    return _get_user_or_404(db, user_id)


# Update user profile fields with role-change restrictions.
@router.put("/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    _ensure_self_or_admin(current_user, user_id)
    user = _get_user_or_404(db, user_id)
    changes = payload.model_dump(exclude_unset=True)
    if "role" in changes and current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can change roles")
    password = changes.pop("password", None)
    if password is not None:
        changes["hashed_password"] = hash_password(password)

    for field, value in changes.items():
        setattr(user, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists")

    db.refresh(user)
    return user


# Delete a user by UUID (admin only).
@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Response:
    user = _get_user_or_404(db, user_id)
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
