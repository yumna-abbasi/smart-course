import asyncio  # Import asyncio for async primitives and background loops.
from dataclasses import dataclass  # Import dataclass for typed event metadata struct.
from datetime import UTC, datetime  # Import UTC/datetime helpers for event timestamps.
import json  # Import JSON serializer/deserializer for Kafka payload envelopes.
import logging  # Import logging for producer/consumer diagnostics.
from typing import Any, Awaitable, Callable  # Import typing helpers for generic handler signatures.

from app.core.config import settings  # Import application settings for Kafka connectivity.

logger = logging.getLogger(__name__)  # Create module logger instance.

EVENT_COURSE_PUBLISHED = "course.published"  # Event topic name for published courses.
EVENT_ENROLLMENT_CREATED = "enrollment.created"  # Event topic name for new enrollments.
EVENT_ENROLLMENT_CANCELLED = "enrollment.cancelled"  # Event topic name for enrollment cancellations.
EVENT_PROGRESS_UPDATED = "progress.updated"  # Event topic name for progress updates.
EVENT_COURSE_COMPLETED = "course.completed"  # Event topic name for course completions.

_producer = None  # Singleton producer holder reused across publish calls.
_producer_lock = asyncio.Lock()  # Async lock protecting producer lazy initialization.
_missing_kafka_client_logged = False  # Guard to avoid repeating missing-library logs.


@dataclass(frozen=True)  # Make event metadata immutable and lightweight.
class KafkaEventMetadata:  # Define metadata passed to consumer handlers.
    topic: str  # Kafka topic from which the message was consumed.
    offset: int  # Kafka offset for observability and replay.
    partition: int  # Kafka partition id for ordering/debug.
    key: str | None  # Decoded message key when provided.


def _serialize_event_value(value: Any) -> bytes:  # Serialize event envelope to bytes for Kafka.
    return json.dumps(value, default=str).encode("utf-8")  # Encode JSON payload as UTF-8 bytes.


def _deserialize_event_value(value: bytes) -> dict | None:  # Deserialize Kafka bytes into dict payload.
    try:  # Guard JSON decoding with exception handling.
        decoded = json.loads(value.decode("utf-8"))  # Decode bytes as UTF-8 JSON string and parse.
    except Exception:  # Handle malformed JSON payloads gracefully.
        return None  # Drop invalid payloads by returning None.
    if not isinstance(decoded, dict):  # Ensure decoded payload is an object.
        return None  # Ignore non-object payload structures.
    return decoded  # Return validated dict payload.


async def _ensure_producer():  # Lazily initialize and return shared Kafka producer instance.
    global _producer  # Access module-level producer singleton.
    global _missing_kafka_client_logged  # Access guard flag for missing client logging.
    if _producer is not None:  # Fast path when producer already exists.
        return _producer  # Reuse existing producer.
    async with _producer_lock:  # Serialize concurrent initialization calls.
        if _producer is not None:  # Re-check after acquiring lock.
            return _producer  # Return producer if another coroutine created it.
        try:  # Attempt lazy import of Kafka producer client.
            from aiokafka import AIOKafkaProducer  # Import aiokafka producer class.
        except Exception:  # Handle missing aiokafka dependency.
            if not _missing_kafka_client_logged:  # Log missing dependency only once.
                logger.exception("Kafka producer unavailable because aiokafka is not installed")  # Emit useful failure context.
                _missing_kafka_client_logged = True  # Mark missing dependency log as emitted.
            return None  # Signal producer is unavailable.
        producer = AIOKafkaProducer(  # Build producer with project bootstrap configuration.
            bootstrap_servers=settings.kafka_bootstrap_servers,  # Set Kafka bootstrap broker list.
            value_serializer=_serialize_event_value,  # Use JSON serializer for outgoing envelopes.
        )  # Close producer construction.
        try:  # Attempt producer network start/connect.
            await producer.start()  # Start producer connection lifecycle.
        except Exception:  # Handle broker connection failures.
            logger.exception(  # Emit connection failure log with bootstrap details.
                "Kafka producer failed to connect to bootstrap servers '%s'",  # Message template for connection errors.
                settings.kafka_bootstrap_servers,  # Include configured bootstrap endpoints.
            )  # Close exception log call.
            _producer = None  # Ensure singleton remains unset on failure.
            return None  # Signal producer is unavailable.
        _producer = producer  # Cache started producer in singleton.
        return _producer  # Return initialized producer.


async def start_kafka_producer() -> None:  # Initialize producer during service startup when possible.
    producer = await _ensure_producer()  # Attempt eager producer setup.
    if producer is None:  # Check whether startup initialization failed.
        logger.warning("Kafka producer was not started; event publishing will be retried lazily")  # Warn that lazy retries will handle later publishes.


async def stop_kafka_producer() -> None:  # Stop producer cleanly during shutdown.
    global _producer  # Access module-level producer singleton.
    if _producer is None:  # No-op when producer was never initialized.
        return  # Exit early.
    await _producer.stop()  # Flush and close producer network resources.
    _producer = None  # Reset singleton for future startup cycles.


async def publish_domain_event(  # Publish a domain event envelope to Kafka.
    event_type: str,  # Kafka topic/event type.
    payload: dict[str, Any],  # Event business payload body.
    source_service: str,  # Logical service name producing this event.
    key: str | None = None,  # Optional message key for partitioning.
) -> None:  # Return after publish attempt completes.
    producer = await _ensure_producer()  # Ensure producer exists before publish.
    if producer is None:  # Skip publish when producer is unavailable.
        logger.warning("Skipping event publish because Kafka producer is unavailable: %s", event_type)  # Emit warning for observability.
        return  # Exit without raising to keep API path resilient.
    envelope = {  # Build canonical event envelope for cross-service consumption.
        "event_type": event_type,  # Include event type name.
        "source_service": source_service,  # Include producer service label.
        "occurred_at": datetime.now(UTC).isoformat(),  # Include event creation timestamp in UTC.
        "payload": payload,  # Include business payload content.
    }  # Close envelope structure.
    message_key = key.encode("utf-8") if key else None  # Encode optional key to bytes.
    await producer.send_and_wait(event_type, envelope, key=message_key)  # Publish envelope to event-type topic.


async def consume_events_forever(  # Run a resilient long-lived Kafka consumer loop.
    *,  # Force keyword-only arguments for readability.
    topics: tuple[str, ...],  # Topic tuple to subscribe to.
    group_id: str,  # Consumer group id for offset tracking.
    handler: Callable[[dict[str, Any], KafkaEventMetadata], Awaitable[None]],  # Async business handler callback.
    error_handler: Callable[[dict[str, Any] | None, KafkaEventMetadata, Exception], None] | None = None,  # Optional synchronous failure hook.
) -> None:  # Return only when task is cancelled.
    global _missing_kafka_client_logged  # Access guard flag for missing client logging.
    try:  # Attempt lazy import of Kafka consumer client.
        from aiokafka import AIOKafkaConsumer  # Import aiokafka consumer class.
    except Exception:  # Handle missing aiokafka dependency.
        if not _missing_kafka_client_logged:  # Log missing dependency only once.
            logger.exception("Kafka consumer unavailable because aiokafka is not installed")  # Emit helpful setup failure log.
            _missing_kafka_client_logged = True  # Mark missing dependency log as emitted.
        while True:  # Keep task alive to avoid crash loops in service runner.
            await asyncio.sleep(300)  # Sleep and retry dependency availability periodically.

    while True:  # Outer loop recreates consumer after failures.
        consumer = None  # Initialize consumer holder for finally cleanup.
        try:  # Start/restart consumer and process records.
            consumer = AIOKafkaConsumer(  # Create Kafka consumer instance.
                *topics,  # Subscribe to requested topics.
                bootstrap_servers=settings.kafka_bootstrap_servers,  # Set bootstrap broker list.
                group_id=group_id,  # Set consumer group identifier.
                enable_auto_commit=True,  # Enable periodic offset commits.
                auto_offset_reset="latest",  # Start at latest offsets when no commit exists.
            )  # Close consumer construction.
            await consumer.start()  # Open network connection and join consumer group.
            async for msg in consumer:  # Iterate continuously over incoming records.
                message_key = msg.key.decode("utf-8") if isinstance(msg.key, bytes) else None  # Decode message key when available.
                metadata = KafkaEventMetadata(  # Build metadata object for handlers.
                    topic=msg.topic,  # Capture source topic.
                    offset=msg.offset,  # Capture source offset.
                    partition=msg.partition,  # Capture source partition.
                    key=message_key,  # Capture decoded key.
                )  # Close metadata object.
                event = _deserialize_event_value(msg.value)  # Deserialize record value into dict.
                if event is None:  # Skip malformed payloads.
                    continue  # Continue consuming next record.
                try:  # Execute handler with event and metadata.
                    await handler(event, metadata)  # Run business logic callback.
                except Exception as exc:  # Catch handler errors per message.
                    if error_handler is not None:  # Invoke optional error sink when configured.
                        error_handler(event, metadata, exc)  # Send failed event to service-specific dead-letter table.
                    logger.exception(  # Emit handler failure with record coordinates.
                        "Kafka event handler failed for topic '%s' at offset %s",  # Message template for handler errors.
                        metadata.topic,  # Include topic name.
                        metadata.offset,  # Include offset number.
                    )  # Close exception log call.
        except asyncio.CancelledError:  # Handle cooperative task cancellation.
            raise  # Re-raise cancellation to terminate task cleanly.
        except Exception:  # Catch transport/group-level consumer failures.
            logger.exception("Kafka consumer loop crashed for group '%s'; retrying in 5 seconds", group_id)  # Emit restart log with group id.
            await asyncio.sleep(5)  # Back off briefly before restarting consumer.
        finally:  # Always clean up consumer resources.
            if consumer is not None:  # Stop consumer only if it was initialized.
                await consumer.stop()  # Close consumer network/session resources.
