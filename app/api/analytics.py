from datetime import date  # Import date type for query parameter filtering and date-bucket responses.

from fastapi import APIRouter, Depends, HTTPException, Query, status  # Import FastAPI router/dependency/query utilities.
from sqlalchemy import desc, func, select  # Import SQL query helpers for aggregates, ordering, and selects.
from sqlalchemy.orm import Session  # Import SQLAlchemy session type for dependency injection.

from app.core.auth import get_current_user  # Import auth dependency to gate analytics access.
from app.core.database import get_db  # Import DB dependency for request-scoped sessions.
from app.models import AnalyticsFailedEventLog, CompletionFact, Course, CourseStatus, EnrollmentFact, User, UserRole  # Import analytics/core models and enums.
from app.schemas.analytics import (  # Import typed response schemas for analytics endpoints.
    AnalyticsCountRead,  # Import simple count response model.
    CourseCompletionRateRead,  # Import completion-rate response model.
    FailedEventRead,  # Import failed-event response model.
    NewEnrollmentOverTimePointRead,  # Import timeseries point response model.
    PopularCourseRead,  # Import popular-course response model.
)  # End analytics schema imports.

router = APIRouter(tags=["analytics"])  # Create analytics router group.


def _ensure_can_read_analytics(current_user: User) -> None:  # Define permission guard for analytics read endpoints.
    if current_user.role in (UserRole.admin, UserRole.instructor):  # Allow admin and instructor users to read analytics.
        return  # Exit early for authorized roles.
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")  # Deny access to unauthorized roles.


@router.get("/analytics/total-students", response_model=AnalyticsCountRead)  # Register endpoint for total student count metric.
def get_total_students(  # Define handler that returns total count of student users.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> AnalyticsCountRead:  # Return total-students metric response.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    total_students = db.scalar(select(func.count(User.id)).where(User.role == UserRole.student)) or 0  # Count users whose role is student.
    return AnalyticsCountRead(value=int(total_students))  # Return count wrapped in consistent metric envelope.


@router.get("/analytics/total-instructors", response_model=AnalyticsCountRead)  # Register endpoint for total instructor count metric.
def get_total_instructors(  # Define handler that returns total count of instructor users.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> AnalyticsCountRead:  # Return total-instructors metric response.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    total_instructors = db.scalar(select(func.count(User.id)).where(User.role == UserRole.instructor)) or 0  # Count users whose role is instructor.
    return AnalyticsCountRead(value=int(total_instructors))  # Return count wrapped in consistent metric envelope.


@router.get("/analytics/total-courses-published", response_model=AnalyticsCountRead)  # Register endpoint for published course count metric.
def get_total_courses_published(  # Define handler that returns total count of published courses.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> AnalyticsCountRead:  # Return total-courses-published metric response.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    total_published_courses = db.scalar(select(func.count(Course.id)).where(Course.status == CourseStatus.published)) or 0  # Count courses in published status.
    return AnalyticsCountRead(value=int(total_published_courses))  # Return count wrapped in consistent metric envelope.


@router.get("/analytics/new-enrollments-over-time", response_model=list[NewEnrollmentOverTimePointRead])  # Register endpoint for enrollment timeseries metric.
def get_new_enrollments_over_time(  # Define handler that returns enrollments grouped by enrolled date.
    start_date: date | None = Query(default=None),  # Receive optional inclusive start-date filter.
    end_date: date | None = Query(default=None),  # Receive optional inclusive end-date filter.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> list[NewEnrollmentOverTimePointRead]:  # Return ordered date-bucketed enrollment counts.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    stmt = select(  # Build aggregate select for enrollment date buckets.
        EnrollmentFact.enrolled_date.label("date"),  # Select enrolled date bucket.
        func.count(EnrollmentFact.id).label("count"),  # Select count of enrollment facts in each bucket.
    )  # End base select list.
    if start_date is not None:  # Apply optional lower-bound date filter when provided.
        stmt = stmt.where(EnrollmentFact.enrolled_date >= start_date)  # Restrict rows to start date and later.
    if end_date is not None:  # Apply optional upper-bound date filter when provided.
        stmt = stmt.where(EnrollmentFact.enrolled_date <= end_date)  # Restrict rows to end date and earlier.
    rows = db.execute(  # Execute grouped timeseries query.
        stmt.group_by(EnrollmentFact.enrolled_date).order_by(EnrollmentFact.enrolled_date)  # Group/order by enrolled date for chronological response.
    ).all()  # Materialize result rows.
    return [  # Convert SQL rows into typed response models.
        NewEnrollmentOverTimePointRead(date=row.date, count=int(row.count))  # Build response point from date/count row.
        for row in rows  # Iterate through grouped result rows.
    ]  # End typed response list.


@router.get("/analytics/most-popular-courses", response_model=list[PopularCourseRead])  # Register endpoint for top enrolled courses ranking.
def get_most_popular_courses(  # Define handler that returns most popular courses by enrollment count.
    limit: int = Query(default=10, ge=1, le=100),  # Receive ranking limit with safe bounds.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> list[PopularCourseRead]:  # Return ranked list of popular courses.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    rows = db.execute(  # Execute ranking query against enrollment facts.
        select(  # Build select for course popularity metrics.
            EnrollmentFact.course_id.label("course_id"),  # Select course identifier.
            Course.title.label("course_title"),  # Select optional course title.
            func.count(EnrollmentFact.id).label("enrollments"),  # Select enrollment count per course.
        )  # End ranking select list.
        .join(Course, Course.id == EnrollmentFact.course_id, isouter=True)  # Outer join courses so facts still count even if course row is absent.
        .group_by(EnrollmentFact.course_id, Course.title)  # Group by course id/title for aggregate counts.
        .order_by(desc("enrollments"), EnrollmentFact.course_id)  # Order by highest enrollments first with deterministic tie-breaker.
        .limit(limit)  # Restrict results to requested top N size.
    ).all()  # Materialize result rows.
    return [  # Convert SQL rows into typed response models.
        PopularCourseRead(  # Build popular-course response row.
            course_id=row.course_id,  # Set course identifier.
            course_title=row.course_title,  # Set optional course title.
            enrollments=int(row.enrollments),  # Set aggregated enrollment count.
        )  # End popular-course response row.
        for row in rows  # Iterate over ranking rows.
    ]  # End response list.


@router.get("/analytics/course-completion-rate", response_model=CourseCompletionRateRead)  # Register endpoint for overall completion-rate metric.
def get_course_completion_rate(  # Define handler that returns aggregate completion-rate statistics.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> CourseCompletionRateRead:  # Return aggregate completion-rate response.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    total_enrollments = int(db.scalar(select(func.count(EnrollmentFact.id))) or 0)  # Compute denominator from enrollment facts.
    total_completions = int(db.scalar(select(func.count(CompletionFact.id))) or 0)  # Compute numerator from completion facts.
    completion_rate = 0.0 if total_enrollments == 0 else round((total_completions / total_enrollments) * 100, 2)  # Compute percentage with divide-by-zero guard.
    return CourseCompletionRateRead(  # Build completion-rate response model.
        total_enrollments=total_enrollments,  # Return total enrollment count.
        total_completions=total_completions,  # Return total completion count.
        completion_rate_percentage=completion_rate,  # Return computed completion percentage.
    )  # End completion-rate response.


@router.get("/analytics/failed-events", response_model=list[FailedEventRead])  # Register endpoint for failed analytics event log rows.
def get_failed_events(  # Define handler that returns failed-event log entries.
    resolved: bool | None = Query(default=None),  # Receive optional resolved-status filter.
    limit: int = Query(default=50, ge=1, le=500),  # Receive page size bound for result list.
    db: Session = Depends(get_db),  # Inject request-scoped DB session.
    current_user: User = Depends(get_current_user),  # Inject authenticated user.
) -> list[FailedEventRead]:  # Return filtered failed-event log rows.
    _ensure_can_read_analytics(current_user)  # Enforce analytics read permission.
    stmt = select(AnalyticsFailedEventLog)  # Build base select for failed-event rows.
    if resolved is not None:  # Apply optional resolved flag filter when provided.
        stmt = stmt.where(AnalyticsFailedEventLog.resolved == resolved)  # Restrict rows by resolved state.
    rows = db.scalars(  # Execute failed-event query with ordering and limit.
        stmt.order_by(desc(AnalyticsFailedEventLog.failed_at), desc(AnalyticsFailedEventLog.id)).limit(limit)  # Return newest failed events first.
    ).all()  # Materialize ORM rows.
    return [FailedEventRead.model_validate(row) for row in rows]  # Convert ORM rows to typed response models.
