import asyncio
import logging

from app.core.database import init_db
from app.services.notification_consumer import run_notification_consumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run() -> None:
    await init_db()
    await run_notification_consumer()


if __name__ == "__main__":
    asyncio.run(run())
