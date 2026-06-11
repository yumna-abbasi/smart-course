from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("auth-service")
setup_tracing("auth-service")

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.admin import router as admin_router  # noqa: E402
from app.api.auth import router as auth_router  # noqa: E402
from app.api.internal import router as internal_router  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402

app = FastAPI(title="SmartCourse — Auth Service", version="1.0.0")
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(internal_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": "auth-service"}
