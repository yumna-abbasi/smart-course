"""
OpenTelemetry, Prometheus, and structured-JSON logging utilities shared
across all SmartCourse microservices.

Typical usage in a FastAPI service's main.py:

    from smartcourse_shared.telemetry import setup_logging, setup_tracing
    setup_logging("user-service")
    setup_tracing("user-service")

For non-FastAPI services (Temporal worker, Kafka consumers) also call:

    from smartcourse_shared.telemetry import start_metrics_server
    start_metrics_server(port=9091)

Traces are exported via OTLP/HTTP to Jaeger (default: http://jaeger:4318/v1/traces).
Override with the OTEL_EXPORTER_OTLP_ENDPOINT environment variable.
"""

import logging
import os
from typing import Any

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Structured JSON logging with trace-context injection
# ---------------------------------------------------------------------------

class _TraceContextFilter(logging.Filter):
    """Injects current OTel trace_id / span_id into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            from opentelemetry import trace  # type: ignore[import]

            ctx = trace.get_current_span().get_span_context()
            if ctx.is_valid:
                record.trace_id = format(ctx.trace_id, "032x")
                record.span_id = format(ctx.span_id, "016x")
            else:
                record.trace_id = ""
                record.span_id = ""
        except Exception:
            record.trace_id = ""
            record.span_id = ""
        return True


def setup_logging(service_name: str, level: int = logging.INFO) -> None:
    """Configure the root logger for JSON output with trace-context fields.

    Every log line will contain ``trace_id`` and ``span_id`` fields so that
    log entries can be correlated with distributed traces in Jaeger.
    """
    from pythonjsonlogger import jsonlogger  # type: ignore[import]

    handler = logging.StreamHandler()
    handler.addFilter(_TraceContextFilter())
    handler.setFormatter(
        jsonlogger.JsonFormatter(
            fmt=(
                "%(asctime)s %(levelname)s %(name)s %(message)s"
                " %(trace_id)s %(span_id)s"
            ),
        )
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # Suppress chatty third-party libraries at WARNING level
    for lib in (
        "aiokafka",
        "sqlalchemy.engine",
        "urllib3",
        "httpx",
        "botocore",
        "boto3",
        "s3transfer",
        "temporalio",
        "asyncio",
    ):
        logging.getLogger(lib).setLevel(logging.WARNING)

    _log.info("JSON logging configured  service=%s", service_name)


# ---------------------------------------------------------------------------
# Distributed tracing (OpenTelemetry → Jaeger via OTLP/HTTP)
# ---------------------------------------------------------------------------

def setup_tracing(service_name: str) -> None:
    """Initialise the global OTel TracerProvider and connect to Jaeger.

    Spans are batched and exported via OTLP/HTTP to avoid the grpcio
    compilation requirement.  The endpoint can be overridden with the
    ``OTEL_EXPORTER_OTLP_ENDPOINT`` environment variable.
    """
    from opentelemetry import trace  # type: ignore[import]
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME  # type: ignore[import]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import]
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore[import]
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import]
        OTLPSpanExporter,
    )

    endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "http://jaeger:4318/v1/traces",
    )
    resource = Resource.create(
        {
            SERVICE_NAME: service_name,
            "service.version": "1.0.0",
            "deployment.environment": os.getenv("ENVIRONMENT", "development"),
        }
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
    )
    trace.set_tracer_provider(provider)
    _log.info(
        "OTel tracing initialised  service=%s  endpoint=%s", service_name, endpoint
    )


def get_tracer(name: str = "smartcourse") -> Any:
    """Return the global tracer.  Call after setup_tracing()."""
    from opentelemetry import trace  # type: ignore[import]

    return trace.get_tracer(name)


# ---------------------------------------------------------------------------
# Prometheus metrics server (non-FastAPI services)
# ---------------------------------------------------------------------------

def start_metrics_server(port: int = 9091) -> None:
    """Start a lightweight Prometheus metrics HTTP server in a daemon thread.

    Intended for services that don't run uvicorn (orchestration-service,
    notification-service).  FastAPI services use prometheus-fastapi-
    instrumentator instead.
    """
    import threading
    from prometheus_client import start_http_server  # type: ignore[import]

    t = threading.Thread(
        target=start_http_server,
        args=(port,),
        daemon=True,
        name=f"prometheus-{port}",
    )
    t.start()
    _log.info("Prometheus metrics server listening on :%d", port)
