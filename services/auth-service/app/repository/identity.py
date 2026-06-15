from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Identity, UserRole


def get_by_id(db: Session, user_id: UUID) -> Identity | None:
    return db.get(Identity, user_id)


def get_by_email(db: Session, email: str) -> Identity | None:
    return db.scalar(select(Identity).where(Identity.email == email))


def get_all(db: Session) -> list[Identity]:
    return list(db.scalars(select(Identity)).all())


def create(db: Session, email: str, hashed_password: str, role: UserRole) -> Identity:
    identity = Identity(email=email, hashed_password=hashed_password, role=role)
    db.add(identity)
    db.commit()
    db.refresh(identity)
    return identity


def update(db: Session, identity: Identity, changes: dict) -> Identity:
    for field, value in changes.items():
        setattr(identity, field, value)
    db.commit()
    db.refresh(identity)
    return identity


def delete(db: Session, identity: Identity) -> None:
    db.delete(identity)
    db.commit()
