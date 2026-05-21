from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
import asyncio  # Import asyncio to manage background Temporal worker task lifecycle.

from app.api.auth import router as auth_router
from app.api.analytics import router as analytics_router  # Import analytics API router.
from app.api.courses import router as courses_router
from app.api.enrollments import router as enrollments_router
from app.api.lessons import router as lessons_router
from app.api.modules import router as modules_router
from app.api.progress import router as progress_router
from app.api.users import router as users_router
from app.core.config import settings
from app.core.database import init_db
from app.core.storage import ensure_bucket_exists
from app.services.kafka_bus import start_kafka_producer, stop_kafka_producer  # Import Kafka producer lifecycle helpers.
from app.services.temporal_worker import run_course_publishing_worker  # Import Temporal worker coroutine.

app = FastAPI()
app.include_router(auth_router)
app.include_router(analytics_router)  # Register analytics endpoints on the main application router.
app.include_router(users_router)
app.include_router(courses_router)
app.include_router(enrollments_router)
app.include_router(progress_router)
app.include_router(modules_router)
app.include_router(lessons_router)


# Patch multipart request schemas so Swagger renders file inputs correctly.
def _patch_multipart_file_schema(openapi_schema: dict) -> None:
    # Walk all path operations and normalize multipart file items for Swagger UI.
    for path_item in openapi_schema.get("paths", {}).values():
        for operation in path_item.values():
            # Skip non-operation members.
            if not isinstance(operation, dict):
                continue
            # Extract multipart request schema reference if present.
            multipart_schema_ref = (
                operation.get("requestBody", {})
                .get("content", {})
                .get("multipart/form-data", {})
                .get("schema", {})
                .get("$ref")
            )
            # Continue when operation has no multipart schema component.
            if not multipart_schema_ref:
                continue
            # Resolve referenced component schema name.
            schema_name = multipart_schema_ref.split("/")[-1]
            # Load component body schema.
            body_schema = (
                openapi_schema.get("components", {})
                .get("schemas", {})
                .get(schema_name, {})
            )
            # Inspect each form field in the multipart schema.
            for field_schema in body_schema.get("properties", {}).values():
                # Find array fields whose item is represented as contentMediaType.
                file_items = field_schema.get("items")
                if (
                    isinstance(file_items, dict)
                    and file_items.get("type") == "string"
                    and "contentMediaType" in file_items
                ):
                    # Convert to OpenAPI binary format so Swagger shows file picker.
                    file_items["format"] = "binary"
                    # Remove 3.1 media marker that older Swagger builds render poorly.
                    file_items.pop("contentMediaType", None)


# Build and cache a customized OpenAPI schema for this application.
def custom_openapi() -> dict:
    # Reuse cached schema when already generated.
    if app.openapi_schema:
        return app.openapi_schema
    # Generate default OpenAPI document from routes.
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    # Patch multipart file schema so docs render true upload fields.
    _patch_multipart_file_schema(openapi_schema)
    # Cache and return the final OpenAPI schema.
    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.on_event("startup")
# Run startup initialization tasks for DB and storage dependencies.
def on_startup() -> None:
    # Ensure DB tables exist before serving requests.
    init_db()
    # Ensure MinIO/S3 lesson bucket exists before uploads are attempted.
    ensure_bucket_exists(settings.s3_lesson_bucket)


@app.on_event("startup")
# Start Temporal worker loop for course publishing workflows.
async def on_startup_temporal_worker() -> None:
    # Run worker as a background task tied to application lifecycle.
    app.state.temporal_worker_task = asyncio.create_task(run_course_publishing_worker())


@app.on_event("startup")
# Start Kafka producer for domain-event publishing from API handlers.
async def on_startup_kafka_producer() -> None:
    await start_kafka_producer()


@app.on_event("shutdown")
# Stop Temporal worker background task gracefully during shutdown.
async def on_shutdown_temporal_worker() -> None:
    # Read the background worker task from application state.
    worker_task = getattr(app.state, "temporal_worker_task", None)
    # No-op when startup did not create a task.
    if worker_task is None:
        return
    # Request cooperative cancellation of the worker task.
    worker_task.cancel()
    # Await cancellation completion while suppressing cancellation bubble.
    try:
        await worker_task
    except Exception:
        pass


@app.on_event("shutdown")
# Stop Kafka producer on application shutdown.
async def on_shutdown_kafka_producer() -> None:
    await stop_kafka_producer()


@app.get("/health")
# Provide a lightweight health check endpoint.
def health():
    return {"status": "ok"}
