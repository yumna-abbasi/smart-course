from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(settings.database_url, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS users"))
        # Remove legacy monolithic users table if it exists
        conn.execute(text("DROP TABLE IF EXISTS users.users CASCADE"))
        conn.execute(text("DROP TYPE IF EXISTS users.user_role"))
        # Drop role-split tables so schema changes are applied on restart (dev only)
        conn.execute(text(
            "DROP TABLE IF EXISTS "
            "users.student_profiles, users.instructor_profiles, "
            "users.admin_profiles, users.base_profiles CASCADE"
        ))
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
