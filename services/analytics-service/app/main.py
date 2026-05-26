import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.analytics import router as analytics_router
from app.core.database import init_db
from app.services.analytics_consumer import run_analytics_consumer

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    consumer_task = asyncio.create_task(run_analytics_consumer())
    try:
        yield
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="SmartCourse — Analytics Service", version="1.0.0", lifespan=lifespan)
app.include_router(analytics_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "analytics-service"}
