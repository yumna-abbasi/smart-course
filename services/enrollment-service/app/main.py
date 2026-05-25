from fastapi import FastAPI

from app.api.enrollments import router as enrollments_router
from app.core.database import init_db

app = FastAPI(title="SmartCourse — Enrollment Service", version="1.0.0")
app.include_router(enrollments_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": "enrollment-service"}
