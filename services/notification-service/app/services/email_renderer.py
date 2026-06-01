"""
Renders (to_address, subject, body) from a Kafka event payload.

Email addresses are synthetic (<role>-<uuid>@smartcourse.local) because
user email addresses are not carried in Kafka events.  In production this
module would look up real addresses from user-service.
"""

from smartcourse_shared.events import COURSE_COMPLETED, COURSE_PUBLISHED, ENROLLMENT_CREATED


def render_email(event_type: str, payload: dict) -> tuple[str, str, str]:
    """Return (to_address, subject, body) for the given event."""
    course_id = payload.get("course_id", "unknown")

    if event_type == ENROLLMENT_CREATED:
        user_id = payload.get("user_id", "unknown")
        to = f"user-{user_id}@smartcourse.local"
        subject = "You've been enrolled in a course"
        body = (
            f"Hi,\n\n"
            f"You have successfully enrolled in course {course_id}.\n"
            f"Enrollment ID : {payload.get('enrollment_id', 'unknown')}\n"
            f"Status        : {payload.get('status', 'unknown')}\n\n"
            f"Best regards,\nSmartCourse Team"
        )

    elif event_type == COURSE_PUBLISHED:
        instructor_id = payload.get("instructor_id", "unknown")
        to = f"instructor-{instructor_id}@smartcourse.local"
        subject = "Your course has been published"
        body = (
            f"Hi,\n\n"
            f"Your course {course_id} is now live and accepting enrollments.\n"
            f"Published at  : {payload.get('published_at', 'unknown')}\n\n"
            f"Best regards,\nSmartCourse Team"
        )

    elif event_type == COURSE_COMPLETED:
        user_id = payload.get("user_id", "unknown")
        to = f"user-{user_id}@smartcourse.local"
        subject = "Congratulations — you completed a course!"
        body = (
            f"Hi,\n\n"
            f"Congratulations! You have completed course {course_id}.\n"
            f"Completion    : {payload.get('completion_percentage', 100)}%\n"
            f"Completed at  : {payload.get('completed_at', 'unknown')}\n\n"
            f"Best regards,\nSmartCourse Team"
        )

    else:
        raise ValueError(f"No email template defined for event_type={event_type!r}")

    return to, subject, body
