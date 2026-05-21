import json  # Import json to serialize payload content for S3 summary uploads.
from uuid import UUID  # Import UUID to parse string identifiers before DB lookup.

from temporalio import activity  # Import Temporal activity decorator/runtime APIs.

from app.core.config import settings  # Import settings for bucket configuration.
from app.core.database import SessionLocal  # Import DB session factory for lookup activity.
from app.models import Course  # Import Course model used to resolve instructor ownership.
from app.services.celery_dispatcher import dispatch_celery_task  # Import shared Celery dispatch helper.


@activity.defn(name="trigger_process_course_content_task")  # Register activity that triggers content processing background job.
async def trigger_process_course_content_task(  # Define activity wrapper around Celery content processing task.
    course_id: str,  # Receive target course id from workflow.
    content_version_id: str,  # Receive prepared content version id from workflow.
) -> dict:  # Return Celery task result payload.
    return await dispatch_celery_task(  # Dispatch Celery task and await completion.
        "process_course_content_task",  # Route to content processing Celery task.
        kwargs={  # Build task keyword args payload.
            "course_id": course_id,  # Pass course id through to worker task.
            "content_version_id": content_version_id,  # Pass content version id through to worker task.
        },  # End task kwargs payload.
    )  # End Celery dispatch.


@activity.defn(name="trigger_upload_asset_to_s3_task")  # Register activity that uploads summary artifact to object storage.
async def trigger_upload_asset_to_s3_task(  # Define activity wrapper around S3 upload background job.
    course_id: str,  # Receive target course id for key namespacing.
    payload: dict,  # Receive content summary payload to upload.
) -> dict:  # Return Celery upload task result payload.
    return await dispatch_celery_task(  # Dispatch Celery upload task and await completion.
        "upload_asset_to_s3_task",  # Route to asset upload Celery task.
        kwargs={  # Build upload task argument payload.
            "bucket": settings.s3_lesson_bucket,  # Use configured lesson content bucket.
            "key": f"course-publishing/{course_id}/content-summary.json",  # Build deterministic object key by course.
            "body": json.dumps(payload),  # Serialize summary payload to JSON string body.
            "content_type": "application/json",  # Set object content type for downstream readers.
        },  # End upload task kwargs payload.
    )  # End Celery dispatch.


@activity.defn(name="trigger_send_notification_task")  # Register activity that triggers notification background job.
async def trigger_send_notification_task(  # Define activity wrapper around notification Celery task.
    recipient_user_id: str,  # Receive recipient user id.
    trigger_event: str,  # Receive event key used to template notification.
    context_data: dict | None = None,  # Receive optional contextual template data.
    template_name: str | None = None,  # Receive optional explicit template override.
) -> dict:  # Return Celery notification task result payload.
    return await dispatch_celery_task(  # Dispatch Celery notification task and await completion.
        "send_notification_task",  # Route to notification Celery task.
        kwargs={  # Build notification task argument payload.
            "recipient_user_id": recipient_user_id,  # Pass recipient identifier to worker.
            "trigger_event": trigger_event,  # Pass event name to worker.
            "context_data": context_data or {},  # Pass template context or empty map.
            "template_name": template_name,  # Pass explicit template override if provided.
        },  # End notification task kwargs payload.
    )  # End Celery dispatch.


@activity.defn(name="trigger_generate_certificate_task")  # Register activity that triggers certificate generation background job.
async def trigger_generate_certificate_task(  # Define activity wrapper around certificate Celery task.
    enrollment_id: str,  # Receive enrollment id for certificate association.
    user_id: str,  # Receive learner user id for certificate ownership.
    course_id: str,  # Receive course id for certificate context.
) -> dict:  # Return Celery certificate task result payload.
    return await dispatch_celery_task(  # Dispatch Celery certificate task and await completion.
        "generate_certificate_task",  # Route to certificate generation Celery task.
        kwargs={  # Build certificate task argument payload.
            "enrollment_id": enrollment_id,  # Pass enrollment id to worker.
            "user_id": user_id,  # Pass user id to worker.
            "course_id": course_id,  # Pass course id to worker.
        },  # End certificate task kwargs payload.
    )  # End Celery dispatch.


@activity.defn(name="get_course_instructor_id")  # Register activity that resolves a course instructor id from DB.
async def get_course_instructor_id(course_id: str) -> str:  # Define lookup activity used by workflows for notification targeting.
    db = SessionLocal()  # Open a scoped DB session for the lookup.
    try:  # Ensure DB session is always closed after query.
        course = db.get(Course, UUID(course_id))  # Load course row by parsed UUID primary key.
        if course is None:  # Guard against missing course references.
            raise ValueError("Course not found")  # Raise explicit error when course does not exist.
        return str(course.instructor_id)  # Return instructor id as string for workflow serialization.
    finally:  # Always close DB session regardless of outcome.
        db.close()  # Release DB connection back to pool.
