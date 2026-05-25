from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.core.database import init_db

app = FastAPI(title="SmartCourse — User Service", version="1.0.0")
app.include_router(auth_router)
app.include_router(users_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": "user-service"}
