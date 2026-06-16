"""
Fake SMTP server for local development.

Receives emails and pretty-prints them to stdout — no mail is delivered.
Run with:  python smtp_server.py
"""
import asyncio
import logging
import sys
from email import message_from_bytes

from aiosmtpd.controller import Controller

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    stream=sys.stdout,
    force=True,
)
logger = logging.getLogger("fake-smtp")


class PrintHandler:
    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        msg = message_from_bytes(envelope.content)
        subject = msg.get("Subject", "(no subject)")
        body_part = msg.get_payload()
        if isinstance(body_part, list):
            body = body_part[0].get_payload(decode=True)
        elif isinstance(body_part, str):
            body = body_part.encode()
        else:
            body = body_part or b""
        if isinstance(body, bytes):
            body = body.decode("utf-8", errors="replace")

        logger.info(
            "\n╔══════════════════════════════════════════════════════╗\n"
            "  📧  NEW EMAIL\n"
            "  From    : %s\n"
            "  To      : %s\n"
            "  Subject : %s\n"
            "  ──────────────────────────────────────────────────────\n"
            "%s\n"
            "╚══════════════════════════════════════════════════════╝",
            envelope.mail_from,
            ", ".join(envelope.rcpt_tos),
            subject,
            body.strip(),
        )
        return "250 Message accepted"


async def main() -> None:
    handler = PrintHandler()
    controller = Controller(handler, hostname="0.0.0.0", port=1025)
    controller.start()
    logger.info("Fake SMTP server listening on 0.0.0.0:1025 — ready to receive mail")
    # Block forever; Ctrl-C / SIGTERM stops the container.
    try:
        await asyncio.get_event_loop().create_future()
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        controller.stop()
        logger.info("Fake SMTP server stopped")


if __name__ == "__main__":
    asyncio.run(main())
