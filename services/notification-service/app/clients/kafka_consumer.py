import asyncio
import inspect
import json
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KafkaEventMetadata:
    topic: str
    offset: int
    partition: int
    key: str | None


def _deserialize(value: bytes) -> dict | None:
    try:
        decoded = json.loads(value.decode("utf-8"))
    except Exception:
        return None
    return decoded if isinstance(decoded, dict) else None


async def consume_events_forever(
    *,
    topics: tuple[str, ...],
    group_id: str,
    handler: Callable[[dict[str, Any], KafkaEventMetadata], Awaitable[None]],
    error_handler: (
        Callable[[dict[str, Any] | None, KafkaEventMetadata, Exception], Awaitable[None]]
        | Callable[[dict[str, Any] | None, KafkaEventMetadata, Exception], None]
        | None
    ) = None,
) -> None:
    try:
        from aiokafka import AIOKafkaConsumer, TopicPartition
    except Exception:
        logger.exception("aiokafka not installed — consumer disabled")
        while True:
            await asyncio.sleep(300)
        return  # unreachable but keeps type-checkers happy

    while True:
        consumer = None
        try:
            # Do NOT pass topics to the constructor — that triggers subscribe() and the group
            # coordinator, which causes an infinite rebalance loop with Confluent Kafka 7.6 +
            # aiokafka 0.14. Instead we use manual assign() after start() so we retain group
            # offset tracking (group_id + enable_auto_commit) without rebalance overhead.
            consumer = AIOKafkaConsumer(
                bootstrap_servers=settings.kafka_bootstrap_servers,
                group_id=group_id,
                enable_auto_commit=True,
                auto_offset_reset="latest",
            )
            await consumer.start()

            # Populate partition metadata. force_metadata_update() is synchronous and
            # triggers a metadata fetch; the brief sleep lets it propagate.
            consumer._client.force_metadata_update()
            await asyncio.sleep(0.5)

            tps: list[TopicPartition] = []
            for topic in topics:
                partitions = consumer.partitions_for_topic(topic)  # sync, not awaitable
                for p in (partitions or set()):
                    tps.append(TopicPartition(topic, p))

            if not tps:
                logger.warning("No partitions found for topics %s — retrying in 10 s", topics)
                await consumer.stop()
                consumer = None
                await asyncio.sleep(10)
                continue

            consumer.assign(tps)
            logger.info("Assigned partitions: %s", [str(tp) for tp in tps])

            async for msg in consumer:
                key = msg.key.decode("utf-8") if isinstance(msg.key, bytes) else None
                metadata = KafkaEventMetadata(
                    topic=msg.topic,
                    offset=msg.offset,
                    partition=msg.partition,
                    key=key,
                )
                event = _deserialize(msg.value)
                if event is None:
                    continue
                try:
                    await handler(event, metadata)
                except Exception as exc:
                    if error_handler is not None:
                        if inspect.iscoroutinefunction(error_handler):
                            await error_handler(event, metadata, exc)
                        else:
                            error_handler(event, metadata, exc)
                    logger.exception(
                        "Handler failed for topic '%s' at offset %s", metadata.topic, metadata.offset
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Consumer loop crashed for group '%s'; retrying in 5s", group_id)
            await asyncio.sleep(5)
        finally:
            if consumer is not None:
                await consumer.stop()
