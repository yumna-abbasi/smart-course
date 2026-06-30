import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    auth_service_url: str = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8006")
    user_service_url: str = os.getenv("USER_SERVICE_URL", "http://user-service:8001")
    course_service_url: str = os.getenv("COURSE_SERVICE_URL", "http://course-service:8002")
    enrollment_service_url: str = os.getenv("ENROLLMENT_SERVICE_URL", "http://enrollment-service:8003")
    progress_service_url: str = os.getenv("PROGRESS_SERVICE_URL", "http://progress-service:8004")
    analytics_service_url: str = os.getenv("ANALYTICS_SERVICE_URL", "http://analytics-service:8005")
    ai_service_url: str = os.getenv("AI_SERVICE_URL", "http://ai-service:8007")


settings = Settings()
