from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.user_service_client import create_user_profile
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Identity, UserRole
from app.schemas import AccessTokenRead, IdentityRead, LoginRequest, UserCreate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register/student", response_model=IdentityRead, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Identity:
    identity = Identity(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=UserRole.student,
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


@router.post("/login", response_model=AccessTokenRead)
def login_user(payload: LoginRequest, db: Session = Depends(get_db)) -> AccessTokenRead:
    identity = db.scalar(select(Identity).where(Identity.email == payload.email))
    if identity is None or not verify_password(payload.password, identity.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not identity.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")

    access_token = create_access_token(subject=str(identity.id), role=identity.role.value)
    return AccessTokenRead(access_token=access_token, role=identity.role, user=identity)
