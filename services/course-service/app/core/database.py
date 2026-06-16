from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

_SCHEMA = "courses"

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {_SCHEMA}"))
        conn.execute(text(f"DROP TABLE IF EXISTS {_SCHEMA}.publishing_jobs CASCADE"))
        conn.execute(text(f"DROP TYPE IF EXISTS {_SCHEMA}.publishing_job_status"))
    import app.models.course  # noqa: F401
    Base.metadata.create_all(bind=engine)
