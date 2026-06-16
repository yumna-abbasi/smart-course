from smartcourse_shared.telemetry import setup_logging, setup_tracing

setup_logging("api-gateway")
setup_tracing("api-gateway")

from fastapi import FastAPI  # noqa: E402
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: E402
from prometheus_fastapi_instrumentator import Instrumentator  # noqa: E402

from app.api.proxy import router as proxy_router  # noqa: E402

app = FastAPI(
    title="SmartCourse — API Gateway",
    version="1.0.0",
    description="Single entry point. Verifies JWTs and routes requests to backend services.",
)
app.include_router(proxy_router)

FastAPIInstrumentor.instrument_app(app)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": "api-gateway"}
