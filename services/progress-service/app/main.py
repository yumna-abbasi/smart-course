from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("progress-service")
setup_tracing("progress-service")

import asyncio  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor  # noqa: E402
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.progress import router as progress_router  # noqa: E402
from app.core.cache import connect_redis, disconnect_redis  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402
from app.services.progress_consumer import run_progress_consumer  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    connect_redis()
    consumer_task = asyncio.create_task(run_progress_consumer())
    try:
        yield
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
        disconnect_redis()


app = FastAPI(title="SmartCourse — Progress Service", version="1.0.0", lifespan=lifespan)
app.include_router(progress_router)

FastAPIInstrumentor.instrument_app(app)
SQLAlchemyInstrumentor().instrument(engine=engine)
HTTPXClientInstrumentor().instrument()
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.get("/health")
def health():
    return {"status": "ok", "service": "progress-service"}
