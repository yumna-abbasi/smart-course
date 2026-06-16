from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.database import get_db
from app.models import Identity
from app.schemas import AdminUserCreate, AdminUserUpdate, IdentityRead
from app.service import identity as identity_service

router = APIRouter(prefix="/auth/admin", tags=["admin"])


@router.post("/users", response_model=IdentityRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Identity:
    return identity_service.create_user(db, background_tasks, payload)


@router.put("/users/{user_id}", response_model=IdentityRead)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Identity:
    return identity_service.update_user(db, user_id, payload)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Response:
    identity_service.delete_user(db, user_id, background_tasks)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
