from datetime import date

from sqlalchemy.orm import Session

from app.core.cache import (
    ANALYTICS_COMPLETION_RATE,
    ANALYTICS_TOTAL_COURSES_PUBLISHED,
    ANALYTICS_TOTAL_INSTRUCTORS,
    ANALYTICS_TOTAL_STUDENTS,
    analytics_enrollments_over_time_key,
    analytics_popular_courses_key,
    cache_get,
    cache_set,
)
from app.repository import analytics as analytics_repo
from app.schemas import (
    AnalyticsCountRead,
    CourseCompletionRateRead,
    FailedEventRead,
    NewEnrollmentOverTimePointRead,
    PopularCourseRead,
)


def get_total_students(db: Session) -> AnalyticsCountRead:
    cached = cache_get(ANALYTICS_TOTAL_STUDENTS)
    if cached is not None:
        return AnalyticsCountRead(**cached)
    result = AnalyticsCountRead(value=analytics_repo.count_students(db))
    cache_set(ANALYTICS_TOTAL_STUDENTS, result.model_dump(mode="json"))
    return result


def get_total_instructors(db: Session) -> AnalyticsCountRead:
    cached = cache_get(ANALYTICS_TOTAL_INSTRUCTORS)
    if cached is not None:
        return AnalyticsCountRead(**cached)
    result = AnalyticsCountRead(value=analytics_repo.count_instructors(db))
    cache_set(ANALYTICS_TOTAL_INSTRUCTORS, result.model_dump(mode="json"))
    return result


def get_total_courses_published(db: Session) -> AnalyticsCountRead:
    cached = cache_get(ANALYTICS_TOTAL_COURSES_PUBLISHED)
    if cached is not None:
        return AnalyticsCountRead(**cached)
    result = AnalyticsCountRead(value=analytics_repo.count_courses_published(db))
    cache_set(ANALYTICS_TOTAL_COURSES_PUBLISHED, result.model_dump(mode="json"))
    return result


def get_enrollments_over_time(
    db: Session, start_date: date | None, end_date: date | None
) -> list[NewEnrollmentOverTimePointRead]:
    key = analytics_enrollments_over_time_key(
        str(start_date) if start_date else None,
        str(end_date) if end_date else None,
    )
    cached = cache_get(key)
    if cached is not None:
        return [NewEnrollmentOverTimePointRead(**item) for item in cached]
    rows = analytics_repo.get_enrollments_over_time(db, start_date, end_date)
    results = [NewEnrollmentOverTimePointRead(date=row.date, count=int(row.count)) for row in rows]
    cache_set(key, [r.model_dump(mode="json") for r in results])
    return results


def get_most_popular_courses(db: Session, limit: int) -> list[PopularCourseRead]:
    key = analytics_popular_courses_key(limit)
    cached = cache_get(key)
    if cached is not None:
        return [PopularCourseRead(**item) for item in cached]
    rows = analytics_repo.get_popular_courses(db, limit)
    results = [PopularCourseRead(course_id=row.course_id, enrollments=int(row.enrollments)) for row in rows]
    cache_set(key, [r.model_dump(mode="json") for r in results])
    return results


def get_course_completion_rate(db: Session) -> CourseCompletionRateRead:
    cached = cache_get(ANALYTICS_COMPLETION_RATE)
    if cached is not None:
        return CourseCompletionRateRead(**cached)
    total_enrollments, total_completions = analytics_repo.get_completion_rate(db)
    completion_rate = (
        0.0 if total_enrollments == 0 else round((total_completions / total_enrollments) * 100, 2)
    )
    result = CourseCompletionRateRead(
        total_enrollments=total_enrollments,
        total_completions=total_completions,
        completion_rate_percentage=completion_rate,
    )
    cache_set(ANALYTICS_COMPLETION_RATE, result.model_dump(mode="json"))
    return result


def get_ai_usage(db: Session, course_id: str | None) -> "AIInteractionUsageRead":
    from app.schemas import AIInteractionUsageRead
    data = analytics_repo.get_ai_usage(db, course_id)
    return AIInteractionUsageRead(**data)


def get_failed_events(db: Session, resolved: bool | None, limit: int) -> list[FailedEventRead]:
    rows = analytics_repo.get_failed_events(db, resolved, limit)
    return [FailedEventRead.model_validate(row) for row in rows]
