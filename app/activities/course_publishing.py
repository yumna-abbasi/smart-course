from datetime import UTC, datetime  # Import timezone-aware datetime helpers for status timestamps.
import logging
from uuid import UUID  # Import UUID for id parsing from workflow payload strings.

from sqlalchemy import func, select  # Import SQLAlchemy helpers for aggregate/select queries.
from temporalio import activity  # Import Temporal activity decorators/runtime helpers.

from app.core.database import SessionLocal  # Import session factory for activity DB work.
from app.models import (  # Import models required by course publishing activities.
    Content,  # Import content model for lesson content existence checks.
    Course,  # Import course model for status updates and ownership checks.
    CourseContentVersion,  # Import content version model for snapshot creation.
    CourseStatus,  # Import course status enum for state transitions.
    Lesson,  # Import lesson model for module/lesson tree traversal.
    Module,  # Import module model for module existence and ordering checks.
    PublishingJob,  # Import publishing job model for workflow progress tracking.
    PublishingJobStatus,  # Import publishing job status enum for transitions.
)  # End grouped model imports.
from app.services.kafka_bus import EVENT_COURSE_PUBLISHED, publish_domain_event

logger = logging.getLogger(__name__)


def _get_publishing_job(db, course_id: UUID, workflow_id: str) -> PublishingJob | None:  # Resolve publishing job row by course/workflow ids.
    return db.scalar(  # Return first matching publishing job row.
        select(PublishingJob).where(  # Build query on publishing_jobs table.
            PublishingJob.course_id == course_id,  # Filter by target course id.
            PublishingJob.temporal_workflow_id == workflow_id,  # Filter by Temporal workflow id.
        )  # End where clause.
    )  # End scalar query evaluation.


@activity.defn(name="validate_course_for_publishing")  # Register validation activity with explicit Temporal name.
async def validate_course_for_publishing(  # Validate course shape and ownership before publication.
    course_id: str,  # Receive course id as serialized string from workflow.
    actor_user_id: str,  # Receive caller id as serialized string from workflow.
    workflow_id: str,  # Receive Temporal workflow id for job status updates.
) -> dict:  # Return structured validation outcome payload.
    db = SessionLocal()  # Open a new database session for the activity.
    try:  # Start guarded DB interaction block.
        parsed_course_id = UUID(course_id)  # Parse course uuid from workflow payload string.
        parsed_actor_id = UUID(actor_user_id)  # Parse actor uuid from workflow payload string.
        course = db.get(Course, parsed_course_id)  # Load the target course row.
        job = _get_publishing_job(db, parsed_course_id, workflow_id)  # Load associated publishing job row.
        if job is not None and job.status == PublishingJobStatus.queued:  # Promote queued jobs to running state once validation starts.
            job.status = PublishingJobStatus.running  # Mark publishing job as running.
            job.started_at = datetime.now(UTC).replace(tzinfo=None)  # Record naive UTC start timestamp.
            db.commit()  # Persist job state transition.
        if course is None:  # Fail validation when course id is invalid.
            return {"ok": False, "reason": "Course not found"}  # Return validation failure with reason text.
        if course.instructor_id != parsed_actor_id:  # Ensure publisher owns the course.
            return {"ok": False, "reason": "Instructor does not own this course"}  # Return ownership validation failure.
        if not course.title or not course.title.strip():  # Ensure title is present and not whitespace-only.
            return {"ok": False, "reason": "Course title is required"}  # Return missing title failure.
        if not course.description or not course.description.strip():  # Ensure description is present and not whitespace-only.
            return {"ok": False, "reason": "Course description is required"}  # Return missing description failure.
        modules = list(  # Materialize ordered module collection for the course.
            db.scalars(  # Execute module query.
                select(Module)  # Select module rows.
                .where(Module.course_id == parsed_course_id)  # Filter modules by course id.
                .order_by(Module.order_index.asc())  # Keep deterministic module order.
            ).all()  # Resolve all matching module rows.
        )  # End module materialization.
        if not modules:  # Ensure at least one module exists.
            return {"ok": False, "reason": "Course must have at least one module"}  # Return missing module failure.
        for module in modules:  # Iterate through each module to validate lesson/content completeness.
            lessons = list(  # Materialize ordered lesson collection for current module.
                db.scalars(  # Execute lesson query for this module.
                    select(Lesson)  # Select lesson rows.
                    .where(Lesson.module_id == module.id)  # Filter by current module id.
                    .order_by(Lesson.order_index.asc())  # Keep deterministic lesson order.
                ).all()  # Resolve all matching lesson rows.
            )  # End lesson materialization.
            if not lessons:  # Ensure module has at least one lesson.
                return {"ok": False, "reason": f"Module '{module.title}' has no lessons"}  # Return missing lesson failure.
            for lesson in lessons:  # Iterate through lessons to ensure each lesson has content.
                content_count = db.scalar(  # Count content rows for current lesson.
                    select(func.count(Content.id)).where(Content.lesson_id == lesson.id)  # Aggregate contents by lesson id.
                )  # End count query.
                if (content_count or 0) == 0:  # Fail when lesson contains no content entries.
                    return {"ok": False, "reason": f"Lesson '{lesson.title}' has no content"}  # Return missing content failure.
        return {"ok": True, "reason": None}  # Return success outcome when all validation checks pass.
    finally:  # Ensure DB session is always closed.
        db.close()  # Close activity DB session.


@activity.defn(name="prepare_course_content")  # Register content preparation activity with explicit Temporal name.
async def prepare_course_content(  # Build a content snapshot/version for a validated course.
    course_id: str,  # Receive course id as serialized string from workflow.
) -> dict:  # Return created content version metadata.
    db = SessionLocal()  # Open a database session for snapshot preparation.
    try:  # Start guarded DB interaction block.
        parsed_course_id = UUID(course_id)  # Parse course uuid from workflow payload string.
        modules = list(  # Materialize ordered modules for snapshot assembly.
            db.scalars(  # Execute module query.
                select(Module)  # Select module rows.
                .where(Module.course_id == parsed_course_id)  # Restrict rows to target course.
                .order_by(Module.order_index.asc())  # Keep modules in authored order.
            ).all()  # Resolve module rows.
        )  # End modules collection materialization.
        snapshot_modules: list[dict] = []  # Initialize snapshot module payload list.
        for module in modules:  # Iterate over modules to capture lessons and content pointers.
            lessons = list(  # Materialize ordered lessons for current module.
                db.scalars(  # Execute lesson query.
                    select(Lesson)  # Select lesson rows.
                    .where(Lesson.module_id == module.id)  # Filter by current module id.
                    .order_by(Lesson.order_index.asc())  # Keep lessons in authored order.
                ).all()  # Resolve lesson rows.
            )  # End lessons materialization.
            snapshot_lessons: list[dict] = []  # Initialize lesson payload list for this module.
            for lesson in lessons:  # Iterate lessons to collect content rows.
                contents = list(  # Materialize all content rows for lesson.
                    db.scalars(  # Execute content query.
                        select(Content)  # Select content rows.
                        .where(Content.lesson_id == lesson.id)  # Filter rows by lesson id.
                        .order_by(Content.created_at.asc())  # Keep contents in creation order.
                    ).all()  # Resolve content rows.
                )  # End contents materialization.
                snapshot_lessons.append(  # Append normalized lesson payload to module snapshot.
                    {  # Begin lesson snapshot object.
                        "id": str(lesson.id),  # Persist lesson id in string form.
                        "title": lesson.title,  # Persist lesson title.
                        "order_index": lesson.order_index,  # Persist lesson order index.
                        "contents": [  # Persist lesson content pointer collection.
                            {  # Begin content snapshot object.
                                "id": str(content.id),  # Persist content id in string form.
                                "s3_bucket": content.s3_bucket,  # Persist source bucket.
                                "s3_key": content.s3_key,  # Persist source object key.
                                "mime_type": content.mime_type,  # Persist mime type.
                            }  # End content snapshot object.
                            for content in contents  # Iterate through lesson contents.
                        ],  # End content pointer collection.
                    }  # End lesson snapshot object.
                )  # End lesson payload append.
            snapshot_modules.append(  # Append normalized module payload to course snapshot.
                {  # Begin module snapshot object.
                    "id": str(module.id),  # Persist module id in string form.
                    "title": module.title,  # Persist module title.
                    "order_index": module.order_index,  # Persist module order index.
                    "lessons": snapshot_lessons,  # Persist nested lesson snapshot list.
                }  # End module snapshot object.
            )  # End module payload append.
        last_version = db.scalar(  # Load the highest existing version number for the course.
            select(func.max(CourseContentVersion.version_number)).where(  # Query max version aggregate.
                CourseContentVersion.course_id == parsed_course_id  # Restrict aggregate to target course.
            )  # End where clause.
        )  # End max aggregate query.
        next_version = (last_version or 0) + 1  # Compute next version number.
        content_version = CourseContentVersion(  # Build new course content version row.
            course_id=parsed_course_id,  # Set course foreign key.
            version_number=next_version,  # Set sequential version number.
            content_snapshot={  # Set JSON snapshot payload.
                "modules": snapshot_modules,  # Persist module/lesson/content tree snapshot.
            },  # End snapshot payload.
        )  # End content version row construction.
        db.add(content_version)  # Stage new content version row for insert.
        db.commit()  # Persist new content version row.
        db.refresh(content_version)  # Refresh ORM instance with generated fields.
        return {  # Return snapshot creation metadata payload.
            "content_version_id": str(content_version.id),  # Return created content version id.
            "version_number": content_version.version_number,  # Return created version number.
        }  # End response payload.
    finally:  # Ensure DB session is always closed.
        db.close()  # Close activity DB session.


@activity.defn(name="finalize_course_publication")  # Register finalizer activity with explicit Temporal name.
async def finalize_course_publication(  # Finalize course/job state after workflow branch completes.
    course_id: str,  # Receive course id as serialized string from workflow.
    workflow_id: str,  # Receive Temporal workflow id for publishing job lookup.
    ok: bool,  # Receive final success flag from workflow branch.
    reason: str | None = None,  # Receive optional failure reason for failed publication.
) -> None:  # Return no value after state persistence.
    db = SessionLocal()  # Open a database session for final state update.
    published_event_payload: dict | None = None
    try:  # Start guarded DB interaction block.
        parsed_course_id = UUID(course_id)  # Parse course uuid from workflow payload string.
        course = db.get(Course, parsed_course_id)  # Load course row for status transition.
        job = _get_publishing_job(db, parsed_course_id, workflow_id)  # Load publishing job row by workflow id.
        now_utc = datetime.now(UTC).replace(tzinfo=None)  # Build naive UTC timestamp for DB fields.
        if course is not None:  # Update course row when it still exists.
            if ok:  # Success branch for publication completion.
                course.status = CourseStatus.published  # Promote course status to published.
                course.published_at = now_utc  # Set published timestamp.
                course.publish_failure_reason = None  # Clear stale failure reason on success.
                published_event_payload = {
                    "course_id": str(course.id),
                    "instructor_id": str(course.instructor_id),
                    "status": course.status.value,
                    "published_at": now_utc.isoformat(),
                }
            else:  # Failure branch for publication completion.
                course.status = CourseStatus.failed  # Mark course status as failed.
                course.published_at = None  # Ensure published timestamp is cleared on failure.
                course.publish_failure_reason = reason or "Publishing validation failed"  # Persist failure reason text.
        if job is not None:  # Update publishing job row when it exists.
            if ok:  # Success branch for job completion.
                job.status = PublishingJobStatus.succeeded  # Mark job status as succeeded.
                job.error_details = None  # Clear stale error details.
            else:  # Failure branch for job completion.
                job.status = PublishingJobStatus.failed  # Mark job status as failed.
                job.error_details = {"reason": reason or "Publishing validation failed"}  # Persist failure details payload.
            job.completed_at = now_utc  # Set job completion timestamp.
        db.commit()  # Persist course/job terminal state updates.
    finally:  # Ensure DB session is always closed.
        db.close()  # Close activity DB session.
    if ok and published_event_payload is not None:
        try:
            await publish_domain_event(
                event_type=EVENT_COURSE_PUBLISHED,
                source_service="Course Service",
                key=published_event_payload["course_id"],
                payload=published_event_payload,
            )
        except Exception:
            logger.exception(
                "Failed to publish course.published event for course_id=%s",
                published_event_payload["course_id"],
            )
