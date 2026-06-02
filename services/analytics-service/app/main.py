from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("analytics-service")
setup_tracing("analytics-service")

import asyncio  # noqa: E402
import logging  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.analytics import router as analytics_router  # noqa: E402
from app.core.cache import connect_redis, disconnect_redis  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402
from app.services.analytics_consumer import run_analytics_consumer  # noqa: E402

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    connect_redis()
    consumer_task = asyncio.create_task(run_analytics_consumer())
    try:
        yield
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
        disconnect_redis()


app = FastAPI(title="SmartCourse — Analytics Service", version="1.0.0", lifespan=lifespan)
app.include_router(analytics_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.get("/health")
def health():
    return {"status": "ok", "service": "analytics-service"}
