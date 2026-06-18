from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.user_service_client import create_user_profile, delete_user_profile
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Identity, UserRole
from app.repository import identity as identity_repo
from app.schemas import AccessTokenRead, AdminUserCreate, AdminUserUpdate, LoginRequest, UserCreate


def _sync_create_profile(db: Session, identity: Identity) -> None:
    try:
        create_user_profile(str(identity.id), identity.email, identity.role.value)
    except Exception as exc:
        identity_repo.delete(db, identity)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration failed: could not initialize user profile",
        ) from exc


def register_student(db: Session, payload: UserCreate) -> Identity:
    try:
        identity = identity_repo.create(db, payload.email, hash_password(payload.password), UserRole.student)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    _sync_create_profile(db, identity)
    return identity


def login(db: Session, payload: LoginRequest) -> AccessTokenRead:
    identity = identity_repo.get_by_email(db, payload.email)
    if identity is None or not verify_password(payload.password, identity.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not identity.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    access_token = create_access_token(subject=str(identity.id), role=identity.role.value)
    return AccessTokenRead(access_token=access_token, role=identity.role, user=identity)


def create_user(db: Session, payload: AdminUserCreate) -> Identity:
    try:
        identity = identity_repo.create(db, payload.email, hash_password(payload.password), payload.role)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )
    _sync_create_profile(db, identity)
    return identity


def update_user(db: Session, user_id: UUID, payload: AdminUserUpdate) -> Identity:
    identity = identity_repo.get_by_id(db, user_id)
    if identity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    changes = payload.model_dump(exclude_unset=True)
    password = changes.pop("password", None)
    if password is not None:
        changes["hashed_password"] = hash_password(password)
    try:
        return identity_repo.update(db, identity, changes)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )


def delete_user(db: Session, user_id: UUID) -> None:
    identity = identity_repo.get_by_id(db, user_id)
    if identity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    try:
        delete_user_profile(str(user_id))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Deletion failed: could not remove user profile",
        ) from exc
    identity_repo.delete(db, identity)
