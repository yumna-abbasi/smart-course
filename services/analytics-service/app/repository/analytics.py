from datetime import date

from sqlalchemy import desc, func, select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from app.models import AnalyticsFailedEventLog, CompletionFact, EnrollmentFact


def count_students(db: Session) -> int:
    return db.scalar(select(func.count(func.distinct(EnrollmentFact.user_id)))) or 0


def count_instructors(db: Session) -> int:
    return (
        db.scalar(
            select(func.count(func.distinct(EnrollmentFact.instructor_id))).where(
                EnrollmentFact.instructor_id.isnot(None)
            )
        )
        or 0
    )


def count_courses_published(db: Session) -> int:
    return db.scalar(select(func.count(func.distinct(EnrollmentFact.course_id)))) or 0


def get_enrollments_over_time(
    db: Session, start_date: date | None, end_date: date | None
) -> list[Row]:
    stmt = select(
        EnrollmentFact.enrolled_date.label("date"),
        func.count(EnrollmentFact.id).label("count"),
    )
    if start_date is not None:
        stmt = stmt.where(EnrollmentFact.enrolled_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(EnrollmentFact.enrolled_date <= end_date)
    return list(db.execute(stmt.group_by(EnrollmentFact.enrolled_date).order_by(EnrollmentFact.enrolled_date)).all())


def get_popular_courses(db: Session, limit: int) -> list[Row]:
    return list(
        db.execute(
            select(
                EnrollmentFact.course_id.label("course_id"),
                func.count(EnrollmentFact.id).label("enrollments"),
            )
            .group_by(EnrollmentFact.course_id)
            .order_by(desc("enrollments"), EnrollmentFact.course_id)
            .limit(limit)
        ).all()
    )


def get_completion_rate(db: Session) -> tuple[int, int]:
    total_enrollments = int(db.scalar(select(func.count(EnrollmentFact.id))) or 0)
    total_completions = int(db.scalar(select(func.count(CompletionFact.id))) or 0)
    return total_enrollments, total_completions


def get_failed_events(
    db: Session, resolved: bool | None, limit: int
) -> list[AnalyticsFailedEventLog]:
    stmt = select(AnalyticsFailedEventLog)
    if resolved is not None:
        stmt = stmt.where(AnalyticsFailedEventLog.resolved == resolved)
    return list(
        db.scalars(
            stmt.order_by(desc(AnalyticsFailedEventLog.failed_at), desc(AnalyticsFailedEventLog.id)).limit(limit)
        ).all()
    )
