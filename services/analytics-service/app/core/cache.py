import json
import logging
from typing import Any

import redis

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None

ANALYTICS_TTL = 600  # 10 minutes

ANALYTICS_TOTAL_STUDENTS = "analytics-service:metric:total_students"
ANALYTICS_TOTAL_INSTRUCTORS = "analytics-service:metric:total_instructors"
ANALYTICS_TOTAL_COURSES_PUBLISHED = "analytics-service:metric:total_courses_published"
ANALYTICS_COMPLETION_RATE = "analytics-service:metric:completion_rate"
ANALYTICS_KEY_PREFIX = "analytics-service:"


def analytics_enrollments_over_time_key(start_date: str | None, end_date: str | None) -> str:
    return f"analytics-service:metric:enrollments_over_time:{start_date or 'none'}:{end_date or 'none'}"


def analytics_popular_courses_key(limit: int) -> str:
    return f"analytics-service:metric:popular_courses:{limit}"


def connect_redis() -> None:
    global _client
    try:
        _client = redis.Redis.from_url(
            settings.redis_url, decode_responses=True, socket_connect_timeout=2
        )
        _client.ping()
        logger.info("Connected to Redis at %s", settings.redis_url)
    except Exception as exc:
        logger.warning("Redis unavailable, caching disabled: %s", exc)
        _client = None


def disconnect_redis() -> None:
    global _client
    if _client:
        _client.close()
        _client = None


def cache_get(key: str) -> Any | None:
    if _client is None:
        return None
    try:
        raw = _client.get(key)
        return json.loads(raw) if raw is not None else None
    except Exception as exc:
        logger.warning("Redis GET error key=%s: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl: int = ANALYTICS_TTL) -> None:
    if _client is None:
        return
    try:
        _client.setex(key, ttl, json.dumps(value, default=str))
    except Exception as exc:
        logger.warning("Redis SET error key=%s: %s", key, exc)


def cache_delete(*keys: str) -> None:
    if _client is None or not keys:
        return
    try:
        _client.delete(*keys)
    except Exception as exc:
        logger.warning("Redis DELETE error keys=%s: %s", keys, exc)


def cache_invalidate_all_analytics() -> None:
    """Delete all analytics:* keys. Called after new facts are written."""
    if _client is None:
        return
    try:
        keys = list(_client.scan_iter(f"{ANALYTICS_KEY_PREFIX}*"))
        if keys:
            _client.delete(*keys)
    except Exception as exc:
        logger.warning("Redis analytics invalidation error: %s", exc)
