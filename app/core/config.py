from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "smartcourse")
    app_env: str = os.getenv("APP_ENV", "development")


settings = Settings()
