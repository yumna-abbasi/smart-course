from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import settings

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongodb_url)
    return _client


def get_db() -> AsyncIOMotorDatabase:
    return get_client()[settings.mongodb_database]


async def init_db() -> None:
    db = get_db()
    await db.notification_templates.create_index("name", unique=True)
    await db.notifications.create_index("recipient_user_id")
    await db.notifications.create_index("trigger_event")
    await db.dead_letters.create_index("source_queue")
    await db.workflow_executions.create_index("entity_id")
