from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Module


def get_by_id(db: Session, module_id: UUID) -> Module | None:
    return db.scalar(select(Module).where(Module.id == module_id))


def get_all(db: Session) -> list[Module]:
    return list(db.scalars(select(Module).order_by(Module.created_at.desc())).all())


def get_by_course_ordered(db: Session, course_id: UUID) -> list[Module]:
    return list(
        db.scalars(
            select(Module).where(Module.course_id == course_id).order_by(Module.order_index.asc())
        ).all()
    )


def create(db: Session, **fields) -> Module:
    module = Module(**fields)
    db.add(module)
    db.commit()
    db.refresh(module)
    return module


def update(db: Session, module: Module, changes: dict) -> Module:
    for field, value in changes.items():
        setattr(module, field, value)
    db.commit()
    db.refresh(module)
    return module


def delete(db: Session, module: Module) -> None:
    db.delete(module)
    db.commit()
