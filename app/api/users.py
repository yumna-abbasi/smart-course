from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.schemas import UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=List[UserRead])
def get_users(db: Session = Depends(get_db)) -> List[User]:
    return list(db.scalars(select(User).order_by(User.created_at.desc())).all())
