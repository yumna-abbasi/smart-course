from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, UserRole, get_current_user
from app.core.database import get_db
from app.schemas import (
    AIInteractionUsageRead,
    AnalyticsCountRead,
    CourseCompletionRateRead,
    FailedEventRead,
    NewEnrollmentOverTimePointRead,
    PopularCourseRead,
)
from app.service import analytics as analytics_service
from fastapi import HTTPException, status

router = APIRouter(tags=["analytics"])


def _ensure_can_read(current_user: CurrentUser) -> None:
    if current_user.role in (UserRole.admin, UserRole.instructor):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


@router.get("/analytics/total-students", response_model=AnalyticsCountRead)
def get_total_students(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read(current_user)
    return analytics_service.get_total_students(db)


@router.get("/analytics/total-instructors", response_model=AnalyticsCountRead)
def get_total_instructors(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read(current_user)
    return analytics_service.get_total_instructors(db)


@router.get("/analytics/total-courses-published", response_model=AnalyticsCountRead)
def get_total_courses_published(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AnalyticsCountRead:
    _ensure_can_read(current_user)
    return analytics_service.get_total_courses_published(db)


@router.get("/analytics/new-enrollments-over-time", response_model=list[NewEnrollmentOverTimePointRead])
def get_new_enrollments_over_time(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[NewEnrollmentOverTimePointRead]:
    _ensure_can_read(current_user)
    return analytics_service.get_enrollments_over_time(db, start_date, end_date)


@router.get("/analytics/most-popular-courses", response_model=list[PopularCourseRead])
def get_most_popular_courses(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[PopularCourseRead]:
    _ensure_can_read(current_user)
    return analytics_service.get_most_popular_courses(db, limit)


@router.get("/analytics/course-completion-rate", response_model=CourseCompletionRateRead)
def get_course_completion_rate(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> CourseCompletionRateRead:
    _ensure_can_read(current_user)
    return analytics_service.get_course_completion_rate(db)


@router.get("/analytics/ai-usage", response_model=AIInteractionUsageRead)
def get_ai_usage(
    course_id: str | None = Query(default=None, description="Filter by course UUID"),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> AIInteractionUsageRead:
    _ensure_can_read(current_user)
    return analytics_service.get_ai_usage(db, course_id)


@router.get("/analytics/failed-events", response_model=list[FailedEventRead])
def get_failed_events(
    resolved: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[FailedEventRead]:
    _ensure_can_read(current_user)
    return analytics_service.get_failed_events(db, resolved, limit)
