from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("enrollment-service")
setup_tracing("enrollment-service")

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.enrollments import router as enrollments_router  # noqa: E402
from app.core.cache import connect_redis, disconnect_redis  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402

app = FastAPI(title="SmartCourse — Enrollment Service", version="1.0.0")
app.include_router(enrollments_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
HTTPXClientInstrumentor().instrument()
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    connect_redis()


@app.on_event("shutdown")
def on_shutdown() -> None:
    disconnect_redis()


@app.get("/health")
def health():
    return {"status": "ok", "service": "enrollment-service"}
