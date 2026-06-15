from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Identity
from app.schemas import AccessTokenRead, IdentityRead, LoginRequest, UserCreate
from app.service import identity as identity_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register/student", response_model=IdentityRead, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Identity:
    return identity_service.register_student(db, background_tasks, payload)


@router.post("/login", response_model=AccessTokenRead)
def login_user(payload: LoginRequest, db: Session = Depends(get_db)) -> AccessTokenRead:
    return identity_service.login(db, payload)
