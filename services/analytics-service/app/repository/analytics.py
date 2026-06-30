from datetime import date

from sqlalchemy import desc, func, select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from app.models import AIInteractionFact, AnalyticsFailedEventLog, CompletionFact, EnrollmentFact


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


def record_ai_interaction(
    db: Session,
    user_id: str,
    course_id: str,
    interaction_type: str,
    was_answered: bool,
    occurred_at: "datetime",
) -> None:
    from uuid import UUID
    db.add(
        AIInteractionFact(
            user_id=UUID(user_id),
            course_id=UUID(course_id),
            interaction_type=interaction_type,
            was_answered=was_answered,
            occurred_at=occurred_at,
        )
    )
    db.commit()


def get_ai_usage(db: Session, course_id: str | None) -> dict:
    from uuid import UUID
    stmt = select(
        AIInteractionFact.interaction_type,
        AIInteractionFact.was_answered,
        func.count(AIInteractionFact.id).label("count"),
    )
    if course_id is not None:
        stmt = stmt.where(AIInteractionFact.course_id == UUID(course_id))
    rows = db.execute(stmt.group_by(AIInteractionFact.interaction_type, AIInteractionFact.was_answered)).all()

    breakdown: dict[str, int] = {}
    total_qa = 0
    total_answered = 0
    total_generation = 0

    for row in rows:
        breakdown[row.interaction_type] = breakdown.get(row.interaction_type, 0) + row.count
        if row.interaction_type == "qa":
            total_qa += row.count
            if row.was_answered:
                total_answered += row.count
        else:
            total_generation += row.count

    return {
        "course_id": course_id,
        "total_interactions": sum(breakdown.values()),
        "total_qa": total_qa,
        "total_answered": total_answered,
        "total_generation": total_generation,
        "breakdown": breakdown,
    }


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
