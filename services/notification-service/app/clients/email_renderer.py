from smartcourse_shared.events import COURSE_COMPLETED, COURSE_PUBLISHED, ENROLLMENT_CREATED


def _recipient(payload: dict, id_field: str, email_field: str, role_prefix: str) -> str:
    """Return the email address from the payload, falling back to a synthetic address."""
    email = payload.get(email_field)
    if email:
        return email
    uid = payload.get(id_field, "unknown")
    return f"{role_prefix}-{uid}@smartcourse.local"


def render_email(event_type: str, payload: dict) -> tuple[str, str, str]:
    """Return (to_address, subject, body) for the given event."""
    course_id = payload.get("course_id", "unknown")

    if event_type == ENROLLMENT_CREATED:
        to = _recipient(payload, "user_id", "user_email", "user")
        subject = "You've been enrolled in a course"
        body = (
            f"Hi,\n\n"
            f"You have successfully enrolled in course {course_id}.\n"
            f"Enrollment ID : {payload.get('enrollment_id', 'unknown')}\n"
            f"Status        : {payload.get('status', 'unknown')}\n\n"
            f"Best regards,\nSmartCourse Team"
        )

    elif event_type == COURSE_PUBLISHED:
        to = _recipient(payload, "instructor_id", "instructor_email", "instructor")
        subject = "Your course has been published"
        body = (
            f"Hi,\n\n"
            f"Your course {course_id} is now live and accepting enrollments.\n"
            f"Published at  : {payload.get('published_at', 'unknown')}\n\n"
            f"Best regards,\nSmartCourse Team"
        )

    elif event_type == COURSE_COMPLETED:
        to = _recipient(payload, "user_id", "user_email", "user")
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
