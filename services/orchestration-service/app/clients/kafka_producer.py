import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_producer = None
_producer_lock = asyncio.Lock()
_missing_client_logged = False


def _serialize(value: Any) -> bytes:
    return json.dumps(value, default=str).encode("utf-8")


async def _ensure_producer():
    global _producer, _missing_client_logged
    if _producer is not None:
        return _producer
    async with _producer_lock:
        if _producer is not None:
            return _producer
        try:
            from aiokafka import AIOKafkaProducer
        except Exception:
            if not _missing_client_logged:
                logger.exception("Kafka producer unavailable: aiokafka not installed")
                _missing_client_logged = True
            return None
        producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=_serialize,
        )
        try:
            await producer.start()
        except Exception:
            logger.exception(
                "Kafka producer failed to connect to '%s'", settings.kafka_bootstrap_servers
            )
            _producer = None
            return None
        _producer = producer
        return _producer


async def publish_domain_event(
    event_type: str,
    payload: dict[str, Any],
    source_service: str,
    key: str | None = None,
) -> None:
    producer = await _ensure_producer()
    if producer is None:
        logger.warning("Skipping event publish — Kafka producer unavailable: %s", event_type)
        return
    envelope = {
        "event_type": event_type,
        "source_service": source_service,
        "occurred_at": datetime.now(UTC).isoformat(),
        "payload": payload,
    }
    message_key = key.encode("utf-8") if key else None
    await producer.send_and_wait(event_type, envelope, key=message_key)
