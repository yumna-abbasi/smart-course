from dataclasses import dataclass
import os

from sqlalchemy import create_engine, text  # Import SQL text helper for cleanup statements.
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

    # Remove temporary consumer tables replaced by ERD-backed service tables.
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS analytics_enrollment_metrics CASCADE"))  # Drop legacy temporary analytics table.
        connection.execute(text("DROP TABLE IF EXISTS notifications CASCADE"))  # Drop legacy temporary notifications table.

    Base.metadata.create_all(bind=engine)


# Provide a scoped SQLAlchemy session dependency for request handlers.
def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
