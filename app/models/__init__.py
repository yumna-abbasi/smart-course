from app.models.course import (
    Content,
    ContentChunk,
    ContentProcessingStatus,
    Course,
    CourseContentVersion,  # Export course content version model.
    CoursePrerequisite,
    CourseStatus,
    Lesson,
    Module,
    PublishingJob,
    PublishingJobStatus,
)
from app.models.enrollment import (
    Enrollment,
    EnrollmentEligibilityCheck,
    EnrollmentEvent,
    EnrollmentEventType,
    EnrollmentStatus,
)
from app.models.analytics import (
    AnalyticsFailedEventLog,  # Export analytics failed-event log model.
    CompletionFact,  # Export completion fact model.
    EnrollmentFact,  # Export enrollment fact model.
    LessonActivityFact,  # Export lesson activity fact model.
    PlatformMetricSnapshot,  # Export platform metric snapshot model.
)
from app.models.notification import (
    DeadLetterMessage,  # Export dead-letter message model.
    Notification,  # Export notification model.
    NotificationChannel,  # Export notification channel enum.
    NotificationStatus,  # Export notification status enum.
    NotificationTemplate,  # Export notification template model.
    WorkflowExecution,  # Export workflow execution model.
)
from app.models.progress import (
    Certificate,
    LearnerProgress,
    LessonCompletion,
    QuizAttempt,
)
from app.models.user import RefreshToken, User, UserProfile, UserRole

__all__ = [
    "User",
    "UserProfile",
    "RefreshToken",
    "UserRole",
    "Course",
    "CourseContentVersion",  # Expose content version symbol to metadata importers.
    "CourseStatus",
    "Module",
    "Lesson",
    "Content",
    "ContentProcessingStatus",
    "ContentChunk",
    "PublishingJob",
    "PublishingJobStatus",
    "CoursePrerequisite",
    "Enrollment",
    "EnrollmentStatus",
    "EnrollmentEligibilityCheck",
    "EnrollmentEvent",
    "EnrollmentEventType",
    "EnrollmentFact",
    "CompletionFact",
    "LessonActivityFact",
    "AnalyticsFailedEventLog",
    "PlatformMetricSnapshot",
    "NotificationTemplate",
    "NotificationChannel",
    "Notification",
    "NotificationStatus",
    "DeadLetterMessage",
    "WorkflowExecution",
    "LearnerProgress",
    "LessonCompletion",
    "QuizAttempt",
    "Certificate",
]
