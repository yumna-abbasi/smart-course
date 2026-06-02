from smartcourse_shared.telemetry import setup_logging, setup_tracing, start_metrics_server

setup_logging("notification-service")
setup_tracing("notification-service")
start_metrics_server(9091)

import asyncio  # noqa: E402
import logging  # noqa: E402

from app.core.database import init_db  # noqa: E402
from app.services.notification_consumer import run_notification_consumer  # noqa: E402

logger = logging.getLogger(__name__)


async def run() -> None:
    await init_db()
    await run_notification_consumer()


if __name__ == "__main__":
    asyncio.run(run())
