from datetime import datetime  # Import datetime for completion timestamp defaults.
import logging  # Import logging for non-fatal event publication failures.
import uuid  # Import uuid module for generating unique workflow ids.
from uuid import UUID  # Import UUID type for path params and permission helpers.

from fastapi import APIRouter, Depends, HTTPException, status  # Import FastAPI router and dependency primitives.
from sqlalchemy import select  # Import SQLAlchemy select for query expressions.
from sqlalchemy.orm import Session  # Import SQLAlchemy session typing.

from app.core.auth import get_current_user  # Import auth dependency that returns current signed-in user.
from app.core.database import get_db  # Import DB dependency that yields request-scoped session.
from app.models import Enrollment, EnrollmentStatus, LearnerProgress, User, UserRole  # Import models/enums used by progress APIs.
from app.schemas import ProgressRead, ProgressUpdate  # Import request/response schemas for progress endpoints.
from app.services.kafka_bus import EVENT_COURSE_COMPLETED, EVENT_PROGRESS_UPDATED, publish_domain_event  # Import progress-related event constants and publisher.
from app.services.temporal import start_course_completion_workflow  # Import Temporal starter for completion workflow.

router = APIRouter(tags=["progress"])  # Create router group for progress endpoints.
logger = logging.getLogger(__name__)  # Create module logger for error reporting.


# Ensure target student progress is readable by self, instructor, or admin.
def _ensure_can_read_student_progress(current_user: User, student_id: UUID) -> None:  # Define permission guard for read operations.
    if current_user.id == student_id:  # Allow learners to read their own progress.
        return  # Exit early when user is reading self progress.
    if current_user.role in (UserRole.instructor, UserRole.admin):  # Allow instructor/admin roles to read learner progress.
        return  # Exit early for privileged roles.
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")  # Deny all other roles.


# Ensure target enrollment progress is writable by self, instructor, or admin.
def _ensure_can_write_progress(current_user: User, enrollment: Enrollment) -> None:  # Define permission guard for update operations.
    if current_user.id == enrollment.user_id:  # Allow learners to update their own enrollment progress.
        return  # Exit early for self updates.
    if current_user.role in (UserRole.instructor, UserRole.admin):  # Allow instructor/admin roles to update learner progress.
        return  # Exit early for privileged roles.
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")  # Deny all other roles.


# Materialize a response DTO from enrollment and learner progress state.
def _to_progress_read(enrollment: Enrollment, progress: LearnerProgress) -> ProgressRead:  # Build API response object from DB records.
    return ProgressRead(  # Return typed response payload for clients.
        id=progress.enrollment_id,  # Use enrollment id as canonical progress id.
        enrollment_id=progress.enrollment_id,  # Echo enrollment id explicitly.
        student_id=enrollment.user_id,  # Return learner id from enrollment.
        course_id=enrollment.course_id,  # Return course id from enrollment.
        status=enrollment.status,  # Return enrollment status as progress state.
        completion_percentage=progress.completion_percentage,  # Return numeric completion percentage.
        started_at=enrollment.enrolled_at,  # Map start timestamp from enrollment enrolled_at.
        completed_at=enrollment.completed_at,  # Map completion timestamp from enrollment completed_at.
    )  # End response payload construction.


# Get enrollment progress by student and course identifiers.
@router.get("/progress/{student_id}/{course_id}", response_model=ProgressRead)  # Register read endpoint by student/course identifiers.
def get_progress_by_student_course(  # Define endpoint handler to fetch progress by student and course.
    student_id: UUID,  # Receive student id path parameter.
    course_id: UUID,  # Receive course id path parameter.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated current user.
) -> ProgressRead:  # Return progress response model.
    _ensure_can_read_student_progress(current_user, student_id)  # Enforce read permission before DB access.

    enrollment = db.scalar(  # Fetch matching enrollment for provided student/course.
        select(Enrollment).where(  # Build enrollment lookup query.
            Enrollment.user_id == student_id,  # Filter by learner id.
            Enrollment.course_id == course_id,  # Filter by course id.
        )  # End enrollment filters.
    )  # Execute query and return first scalar result.
    if enrollment is None:  # Handle case where learner is not enrolled in course.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")  # Return not-found response.

    progress = db.get(LearnerProgress, enrollment.id)  # Load progress record keyed by enrollment id.
    if progress is None:  # Create baseline progress row when first requested and missing.
        progress = LearnerProgress(  # Instantiate initial learner progress row.
            enrollment_id=enrollment.id,  # Link progress to enrollment id.
            user_id=enrollment.user_id,  # Store learner user id for denormalized lookup.
            course_id=enrollment.course_id,  # Store course id for denormalized lookup.
            completion_percentage=0.0,  # Initialize completion percentage at 0.
            total_lessons=0,  # Initialize lesson count metadata to zero.
            completed_lessons=0,  # Initialize completed lesson count metadata to zero.
        )  # End progress object creation.
        db.add(progress)  # Stage new progress row for insert.
        db.commit()  # Persist inserted progress row.
        db.refresh(progress)  # Refresh object with DB-managed defaults.

    return _to_progress_read(enrollment, progress)  # Return mapped response payload.


# Update a learner progress record by progress id (enrollment id).
@router.put("/progress/{progress_id}", response_model=ProgressRead)  # Register update endpoint by progress/enrollment id.
async def update_progress(  # Define endpoint handler to update progress and emit domain events.
    progress_id: UUID,  # Receive progress id path parameter.
    payload: ProgressUpdate,  # Receive progress update request body.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated current user.
) -> ProgressRead:  # Return updated progress response model.
    enrollment = db.get(Enrollment, progress_id)  # Load enrollment row that backs this progress id.
    if enrollment is None:  # Handle missing enrollment/progress references.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress not found")  # Return not-found response.
    previous_status = enrollment.status  # Capture pre-update status for transition detection.

    _ensure_can_write_progress(current_user, enrollment)  # Enforce write permission before modifications.

    progress = db.get(LearnerProgress, progress_id)  # Load progress row by enrollment id primary key.
    if progress is None:  # Create baseline progress row when updating first time and missing.
        progress = LearnerProgress(  # Instantiate initial learner progress row.
            enrollment_id=enrollment.id,  # Link progress to enrollment id.
            user_id=enrollment.user_id,  # Store learner user id for denormalized lookup.
            course_id=enrollment.course_id,  # Store course id for denormalized lookup.
            completion_percentage=0.0,  # Initialize completion percentage at 0.
            total_lessons=0,  # Initialize lesson count metadata to zero.
            completed_lessons=0,  # Initialize completed lesson count metadata to zero.
        )  # End progress object creation.
        db.add(progress)  # Stage new progress row for insert.

    if payload.completion_percentage is not None:  # Apply optional completion percentage update when provided.
        progress.completion_percentage = payload.completion_percentage  # Persist client-provided completion percentage.

    if payload.status is not None:  # Apply optional enrollment status update when provided.
        enrollment.status = payload.status  # Persist client-provided enrollment status.

    if payload.started_at is not None:  # Apply optional started_at override when provided.
        enrollment.enrolled_at = payload.started_at  # Map API started_at to enrollment enrolled_at column.

    if payload.completed_at is not None:  # Apply optional completed_at override when provided.
        enrollment.completed_at = payload.completed_at  # Persist explicit completion timestamp from payload.

    if payload.status == EnrollmentStatus.completed and enrollment.completed_at is None:  # Auto-stamp completion time on first completed transition.
        enrollment.completed_at = datetime.utcnow()  # Set completion timestamp to current UTC time.

    db.commit()  # Persist enrollment/progress updates.
    db.refresh(progress)  # Refresh progress object with committed state.
    db.refresh(enrollment)  # Refresh enrollment object with committed state.
    try:  # Attempt to publish progress/completion domain events without failing the request.
        event_payload = {  # Build shared event payload for Kafka emissions.
            "progress_id": str(progress.enrollment_id),  # Include progress id as string.
            "enrollment_id": str(enrollment.id),  # Include enrollment id as string.
            "user_id": str(enrollment.user_id),  # Include learner user id as string.
            "course_id": str(enrollment.course_id),  # Include course id as string.
            "status": enrollment.status.value,  # Include latest enrollment status value.
            "completion_percentage": progress.completion_percentage,  # Include latest completion percentage.
            "completed_at": enrollment.completed_at.isoformat() if enrollment.completed_at else None,  # Include ISO completion timestamp when available.
        }  # End event payload map.
        await publish_domain_event(  # Publish generic progress-updated event.
            event_type=EVENT_PROGRESS_UPDATED,  # Set event type constant for progress updates.
            source_service="Progress Service",  # Set source service name for downstream consumers.
            key=str(progress.enrollment_id),  # Set partition key to enrollment/progress id.
            payload=event_payload,  # Send shared payload body.
        )  # End progress-updated publish call.
        if enrollment.status == EnrollmentStatus.completed and previous_status != EnrollmentStatus.completed:  # Detect first transition to completed.
            await publish_domain_event(  # Publish course-completed event for downstream workflows.
                event_type=EVENT_COURSE_COMPLETED,  # Set event type constant for course completion.
                source_service="Progress Service",  # Set source service name for downstream consumers.
                key=str(progress.enrollment_id),  # Set partition key to enrollment/progress id.
                payload=event_payload,  # Send shared payload body.
            )  # End course-completed publish call.
            completion_workflow_id = f"course-completion-{progress.enrollment_id}-{uuid.uuid4()}"  # Build unique completion workflow id.
            await start_course_completion_workflow(  # Start Temporal workflow that generates certificate and notification.
                enrollment_id=enrollment.id,  # Pass enrollment id to workflow.
                user_id=enrollment.user_id,  # Pass learner user id to workflow.
                course_id=enrollment.course_id,  # Pass course id to workflow.
                workflow_id=completion_workflow_id,  # Pass unique workflow id.
            )  # End completion workflow start call.
    except Exception:  # Handle non-blocking publish/workflow failures.
        logger.exception("Failed to publish progress events for progress_id=%s", progress.enrollment_id)  # Log failure details for follow-up.

    return _to_progress_read(enrollment, progress)  # Return updated response payload.
