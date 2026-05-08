from dataclasses import dataclass
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


@dataclass(frozen=True)
class DatabaseSettings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://smartcourse:smartcourse@postgres:5432/smartcourse",
    )


db_settings = DatabaseSettings()


class Base(DeclarativeBase):
    pass


engine = create_engine(db_settings.database_url, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Initialize database tables from SQLAlchemy model metadata.
def init_db() -> None:
    # Import models so all table metadata is registered before create_all.
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)


# Provide a scoped SQLAlchemy session dependency for request handlers.
def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
