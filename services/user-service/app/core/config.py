import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://smartcourse:smartcourse@postgres-users:5432/users_db",
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")


settings = Settings()
