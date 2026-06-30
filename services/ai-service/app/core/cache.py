import json
import logging
from typing import Any

import redis

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None
_KEY_PREFIX = "ai-service:"
DEFAULT_TTL = 300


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
        raw = _client.get(f"{_KEY_PREFIX}{key}")
        return json.loads(raw) if raw is not None else None
    except Exception as exc:
        logger.warning("Redis GET error key=%s: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
    if _client is None:
        return
    try:
        _client.setex(f"{_KEY_PREFIX}{key}", ttl, json.dumps(value, default=str))
    except Exception as exc:
        logger.warning("Redis SET error key=%s: %s", key, exc)
