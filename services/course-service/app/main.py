from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("course-service")
setup_tracing("course-service")

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.courses import router as courses_router  # noqa: E402
from app.api.internal import router as internal_router  # noqa: E402
from app.api.lessons import router as lessons_router  # noqa: E402
from app.api.modules import router as modules_router  # noqa: E402
from app.clients.temporal import get_client as get_temporal_client  # noqa: E402
from app.core.cache import connect_redis, disconnect_redis  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402

app = FastAPI(title="SmartCourse — Course Service", version="1.0.0")
app.include_router(courses_router)
app.include_router(modules_router)
app.include_router(lessons_router)
app.include_router(internal_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.on_event("startup")
async def on_startup() -> None:
    init_db()
    connect_redis()
    await get_temporal_client()


@app.on_event("shutdown")
def on_shutdown() -> None:
    disconnect_redis()


@app.get("/health")
def health():
    return {"status": "ok", "service": "course-service"}
