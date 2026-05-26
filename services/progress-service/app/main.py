from fastapi import FastAPI

from app.api.progress import router as progress_router
from app.core.database import init_db

app = FastAPI(title="SmartCourse — Progress Service", version="1.0.0")
app.include_router(progress_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": "progress-service"}
