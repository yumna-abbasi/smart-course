from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("user-service")
setup_tracing("user-service")

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.auth import router as auth_router  # noqa: E402
from app.api.internal import router as internal_router  # noqa: E402
from app.api.users import router as users_router  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402

app = FastAPI(title="SmartCourse — User Service", version="1.0.0")
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(internal_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": "user-service"}
