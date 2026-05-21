from datetime import UTC, datetime  # Import UTC-aware datetime utilities for timestamps.
import uuid  # Import uuid helpers for parsing and deterministic identifier formatting.

from sqlalchemy import func, select  # Import SQL helpers for aggregate and filtered queries.

from app.core.database import SessionLocal, init_db  # Import DB bootstrap and session factory for worker tasks.
from app.core.storage import get_s3_client  # Import S3 client factory for asset uploads.
from app.models import (  # Import models used across Celery background tasks.
    Certificate,  # Import certificate model for completion artifact persistence.
    Content,  # Import content model for publish-content aggregate calculations.
    Course,  # Import course model for existence checks.
    Lesson,  # Import lesson model for publish-content aggregate calculations.
    Module,  # Import module model for publish-content aggregate calculations.
    Notification,  # Import notification model for persisted notification audit.
    NotificationChannel,  # Import notification channel enum for template defaults.
    NotificationStatus,  # Import notification status enum for delivery state.
    NotificationTemplate,  # Import notification template model for reusable templates.
)  # End worker model imports.
from app.worker.celery_app import celery_app  # Import configured Celery app used to register tasks.

# Ensure tables exist before worker starts handling jobs.
init_db()  # Initialize metadata/tables at worker startup for local dev resilience.


def _get_or_create_template(db, template_name: str) -> NotificationTemplate:  # Define helper that fetches or creates notification template.
    template = db.scalar(select(NotificationTemplate).where(NotificationTemplate.name == template_name))  # Query template by unique name.
    if template is not None:  # Return existing template when found.
        return template  # Skip creation when template already exists.
    template = NotificationTemplate(  # Create template row when missing.
        name=template_name,  # Persist provided template name.
        channel=NotificationChannel.email,  # Default notification channel to email.
        subject_template=f"{template_name} notification",  # Build simple default subject template.
        body_template="Generated from Celery background task.",  # Build default body template.
    )  # End template object creation.
    db.add(template)  # Stage template row for insertion.
    db.flush()  # Flush so template id becomes available to caller in same transaction.
    return template  # Return ensured template entity.


@celery_app.task(name="send_notification_task")  # Register Celery task that records outgoing notifications.
def send_notification_task(  # Define task to persist notification delivery record.
    *,  # Enforce keyword-only task arguments.
    recipient_user_id: str,  # Receive recipient user id string.
    trigger_event: str,  # Receive event key used for template selection.
    context_data: dict | None = None,  # Receive optional template context payload.
    template_name: str | None = None,  # Receive optional explicit template name override.
) -> dict:  # Return persisted notification summary payload.
    db = SessionLocal()  # Open task-scoped DB session.
    try:  # Ensure session closes even if task fails.
        template = _get_or_create_template(db, template_name or trigger_event)  # Resolve reusable template by name/event key.
        notification = Notification(  # Create notification row with sent status for local simulation.
            template_id=template.id,  # Link notification to template id.
            recipient_user_id=uuid.UUID(recipient_user_id),  # Parse and persist recipient UUID.
            trigger_event=trigger_event,  # Persist trigger event label.
            context_data=context_data or {},  # Persist context payload or empty map.
            status=NotificationStatus.sent,  # Mark notification as sent.
            retry_count=0,  # Initialize retry count to zero.
            sent_at=datetime.now(UTC).replace(tzinfo=None),  # Persist send timestamp as naive UTC DB value.
        )  # End notification object creation.
        db.add(notification)  # Stage notification row for insert.
        db.commit()  # Persist notification row.
        db.refresh(notification)  # Refresh to populate generated fields.
        return {"notification_id": str(notification.id), "status": notification.status.value}  # Return compact notification result payload.
    finally:  # Always close DB session after task execution.
        db.close()  # Release DB connection back to pool.


@celery_app.task(name="process_course_content_task")  # Register Celery task that computes publish content aggregates.
def process_course_content_task(*, course_id: str, content_version_id: str | None = None) -> dict:  # Define task to summarize course publish content.
    db = SessionLocal()  # Open task-scoped DB session.
    try:  # Ensure session closes even if task fails.
        parsed_course_id = uuid.UUID(course_id)  # Parse course UUID from serialized task arg.
        course = db.get(Course, parsed_course_id)  # Load course row for existence validation.
        if course is None:  # Guard against invalid course id.
            raise ValueError("Course not found")  # Raise explicit task failure for missing course.
        module_count = db.scalar(select(func.count(Module.id)).where(Module.course_id == parsed_course_id))  # Count modules in target course.
        lesson_count = db.scalar(  # Count lessons under modules in target course.
            select(func.count(Lesson.id))  # Build lesson-count aggregate select.
            .join(Module, Lesson.module_id == Module.id)  # Join modules to scope by course.
            .where(Module.course_id == parsed_course_id)  # Filter to target course id.
        )  # Execute lesson-count query.
        content_count = db.scalar(  # Count content rows attached to lessons in target course.
            select(func.count(Content.id))  # Build content-count aggregate select.
            .join(Lesson, Content.lesson_id == Lesson.id)  # Join lessons for module/course traversal.
            .join(Module, Lesson.module_id == Module.id)  # Join modules to scope by course.
            .where(Module.course_id == parsed_course_id)  # Filter to target course id.
        )  # Execute content-count query.
        return {  # Return computed summary payload.
            "course_id": course_id,  # Echo source course id.
            "content_version_id": content_version_id,  # Echo optional content version id.
            "module_count": int(module_count or 0),  # Return module count as int.
            "lesson_count": int(lesson_count or 0),  # Return lesson count as int.
            "content_count": int(content_count or 0),  # Return content count as int.
            "processed_at": datetime.now(UTC).isoformat(),  # Return processing timestamp in ISO format.
        }  # End summary payload.
    finally:  # Always close DB session after task execution.
        db.close()  # Release DB connection back to pool.


@celery_app.task(name="generate_certificate_task")  # Register Celery task that creates/returns learner certificate.
def generate_certificate_task(*, enrollment_id: str, user_id: str, course_id: str) -> dict:  # Define task to ensure certificate exists for completed course.
    db = SessionLocal()  # Open task-scoped DB session.
    try:  # Ensure session closes even if task fails.
        parsed_enrollment_id = uuid.UUID(enrollment_id)  # Parse enrollment UUID from serialized task arg.
        parsed_user_id = uuid.UUID(user_id)  # Parse user UUID from serialized task arg.
        parsed_course_id = uuid.UUID(course_id)  # Parse course UUID from serialized task arg.
        certificate = db.scalar(  # Fetch existing certificate for enrollment/user/course triplet.
            select(Certificate).where(  # Build filtered certificate query.
                Certificate.enrollment_id == parsed_enrollment_id,  # Match enrollment id.
                Certificate.user_id == parsed_user_id,  # Match learner user id.
                Certificate.course_id == parsed_course_id,  # Match course id.
            )  # End certificate query predicates.
        )  # Execute certificate lookup query.
        if certificate is None:  # Create certificate row when one does not already exist.
            certificate = Certificate(  # Instantiate certificate model.
                enrollment_id=parsed_enrollment_id,  # Persist enrollment linkage.
                user_id=parsed_user_id,  # Persist learner linkage.
                course_id=parsed_course_id,  # Persist course linkage.
                certificate_number=f"CERT-{parsed_course_id.hex[:8]}-{parsed_enrollment_id.hex[:8]}",  # Generate deterministic certificate number.
                s3_key=f"certificates/{course_id}/{enrollment_id}.pdf",  # Build expected certificate object key.
            )  # End certificate object creation.
            db.add(certificate)  # Stage certificate row for insertion.
            db.commit()  # Persist new certificate row.
            db.refresh(certificate)  # Refresh object with generated fields.
        return {  # Return certificate summary payload.
            "certificate_id": str(certificate.id),  # Return certificate id string.
            "certificate_number": certificate.certificate_number,  # Return certificate number value.
            "s3_key": certificate.s3_key,  # Return certificate object key value.
        }  # End certificate payload.
    finally:  # Always close DB session after task execution.
        db.close()  # Release DB connection back to pool.


@celery_app.task(name="upload_asset_to_s3_task")  # Register Celery task that uploads generated assets to object storage.
def upload_asset_to_s3_task(  # Define task that uploads text payload to configured S3-compatible bucket.
    *,  # Enforce keyword-only task arguments.
    bucket: str,  # Receive destination bucket name.
    key: str,  # Receive destination object key.
    body: str,  # Receive payload body string.
    content_type: str = "application/json",  # Receive payload content type with JSON default.
) -> dict:  # Return uploaded object metadata payload.
    s3 = get_s3_client()  # Build S3 client from configured credentials/endpoint.
    s3.put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"), ContentType=content_type)  # Upload encoded payload to object storage.
    return {"bucket": bucket, "key": key, "uploaded_at": datetime.now(UTC).isoformat()}  # Return upload result metadata.
