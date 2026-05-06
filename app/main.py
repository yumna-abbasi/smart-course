from fastapi import FastAPI

from app.api.courses import router as courses_router
from app.api.users import router as users_router
from app.core.database import init_db

app = FastAPI()
app.include_router(users_router)
app.include_router(courses_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}
