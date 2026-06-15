from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_instructor_or_admin
from app.core.database import get_db
from app.models import Module
from app.schemas import ModuleCreate, ModuleRead, ModuleUpdate
from app.service import module as module_service

router = APIRouter(prefix="/modules", tags=["modules"])


@router.get("", response_model=List[ModuleRead])
def get_modules(db: Session = Depends(get_db)) -> List[Module]:
    return module_service.get_all(db)


@router.post("", response_model=ModuleRead, status_code=status.HTTP_201_CREATED)
def create_module(
    payload: ModuleCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Module:
    return module_service.create(db, payload, current_user)


@router.get("/{module_id}", response_model=ModuleRead)
def get_module_by_id(module_id: UUID, db: Session = Depends(get_db)) -> Module:
    return module_service.get_by_id(db, module_id)


@router.put("/{module_id}", response_model=ModuleRead)
def update_module(
    module_id: UUID,
    payload: ModuleUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Module:
    return module_service.update(db, module_id, payload, current_user)


@router.delete("/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_module(
    module_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Response:
    module_service.delete(db, module_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
