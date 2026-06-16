import json
import logging
from typing import Any

import redis

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None

ENROLLMENT_TTL = 300  # 5 minutes


def enrollment_key(enrollment_id: str) -> str:
    return f"enrollment-service:enrollment:{enrollment_id}"


def enrollment_student_course_key(student_id: str, course_id: str) -> str:
    return f"enrollment-service:enrollment:{student_id}:{course_id}"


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


def cache_set(key: str, value: Any, ttl: int = ENROLLMENT_TTL) -> None:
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
