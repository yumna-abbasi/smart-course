from app.core.config import settings

# Maps path prefix → backend base URL (longest prefix wins)
ROUTE_TABLE: list[tuple[str, str]] = [
    ("/auth", settings.auth_service_url),
    ("/users", settings.user_service_url),
    ("/courses", settings.course_service_url),
    ("/enrollments", settings.enrollment_service_url),
    ("/progress", settings.progress_service_url),
    ("/analytics", settings.analytics_service_url),
    ("/ai", settings.ai_service_url),
]

# (method, path) pairs that bypass JWT verification
PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/auth/register/student"),
    ("POST", "/auth/login"),
})


def resolve_backend(path: str) -> str | None:
    """Return the backend base URL for the given path, or None if no route matches."""
    for prefix, url in ROUTE_TABLE:
        if path == prefix or path.startswith(prefix + "/"):
            return url
    return None
