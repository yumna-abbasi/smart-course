from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, UserRole, get_current_user
from app.core.database import get_db
from app.models import AnalyticsFailedEventLog, CompletionFact, EnrollmentFact
from app.schemas import (
    AnalyticsCountRead,
    CourseCompletionRateRead,
    FailedEventRead,
    NewEnrollmentOverTimePointRead,
    PopularCourseRead,
)

router = APIRouter(tags=["analytics"])


def _ensure_can_read_analytics(current_user: CurrentUser) -> None:
    if current_user.role in (UserRole.admin, UserRole.instructor):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


@router.get("/analytics/total-students", response_model=AnalyticsCountRead)
def get_total_students(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read_analytics(current_user)
    # Counts distinct students who have ever enrolled (derived from facts).
    count = db.scalar(select(func.count(func.distinct(EnrollmentFact.user_id)))) or 0
    return AnalyticsCountRead(value=int(count))


@router.get("/analytics/total-instructors", response_model=AnalyticsCountRead)
def get_total_instructors(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read_analytics(current_user)
    # Counts distinct instructors whose courses have been enrolled in.
    count = (
        db.scalar(
            select(func.count(func.distinct(EnrollmentFact.instructor_id))).where(
                EnrollmentFact.instructor_id.isnot(None)
            )
        )
        or 0
    )
    return AnalyticsCountRead(value=int(count))


@router.get("/analytics/total-courses-published", response_model=AnalyticsCountRead)
def get_total_courses_published(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read_analytics(current_user)
    # Counts distinct courses that have received at least one enrollment.
    count = db.scalar(select(func.count(func.distinct(EnrollmentFact.course_id)))) or 0
    return AnalyticsCountRead(value=int(count))


@router.get("/analytics/new-enrollments-over-time", response_model=list[NewEnrollmentOverTimePointRead])
def get_new_enrollments_over_time(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[NewEnrollmentOverTimePointRead]:
    _ensure_can_read_analytics(current_user)
    stmt = select(
        EnrollmentFact.enrolled_date.label("date"),
        func.count(EnrollmentFact.id).label("count"),
    )
    if start_date is not None:
        stmt = stmt.where(EnrollmentFact.enrolled_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(EnrollmentFact.enrolled_date <= end_date)
    rows = db.execute(
        stmt.group_by(EnrollmentFact.enrolled_date).order_by(EnrollmentFact.enrolled_date)
    ).all()
    return [NewEnrollmentOverTimePointRead(date=row.date, count=int(row.count)) for row in rows]


@router.get("/analytics/most-popular-courses", response_model=list[PopularCourseRead])
def get_most_popular_courses(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[PopularCourseRead]:
    _ensure_can_read_analytics(current_user)
    rows = db.execute(
        select(
            EnrollmentFact.course_id.label("course_id"),
            func.count(EnrollmentFact.id).label("enrollments"),
        )
        .group_by(EnrollmentFact.course_id)
        .order_by(desc("enrollments"), EnrollmentFact.course_id)
        .limit(limit)
    ).all()
    return [
        PopularCourseRead(course_id=row.course_id, enrollments=int(row.enrollments))
        for row in rows
    ]


@router.get("/analytics/course-completion-rate", response_model=CourseCompletionRateRead)
def get_course_completion_rate(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> CourseCompletionRateRead:
    _ensure_can_read_analytics(current_user)
    total_enrollments = int(db.scalar(select(func.count(EnrollmentFact.id))) or 0)
    total_completions = int(db.scalar(select(func.count(CompletionFact.id))) or 0)
    completion_rate = (
        0.0 if total_enrollments == 0 else round((total_completions / total_enrollments) * 100, 2)
    )
    return CourseCompletionRateRead(
        total_enrollments=total_enrollments,
        total_completions=total_completions,
        completion_rate_percentage=completion_rate,
    )


@router.get("/analytics/failed-events", response_model=list[FailedEventRead])
def get_failed_events(
    resolved: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[FailedEventRead]:
    _ensure_can_read_analytics(current_user)
    stmt = select(AnalyticsFailedEventLog)
    if resolved is not None:
        stmt = stmt.where(AnalyticsFailedEventLog.resolved == resolved)
    rows = db.scalars(
        stmt.order_by(
            desc(AnalyticsFailedEventLog.failed_at), desc(AnalyticsFailedEventLog.id)
        ).limit(limit)
    ).all()
    return [FailedEventRead.model_validate(row) for row in rows]
