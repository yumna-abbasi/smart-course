"""
Pure JWT verification for SmartCourse microservices.

This module has zero external dependencies — only the Python standard library.
It never touches a database or reads from settings; the caller passes the secret
explicitly so each service can source it from its own environment.

Usage in any service:
    from smartcourse_shared.auth import verify_token

    payload = verify_token(token_string, settings.jwt_secret_key)
    user_id = payload["sub"]
    role    = payload["role"]
"""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
from typing import Any

JWT_ALGORITHM = "HS256"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + padding).encode("ascii"))


def verify_token(token: str, secret: str) -> dict[str, Any]:
    """
    Verify a JWT's HMAC-SHA256 signature and expiry claim.

    Returns the decoded payload dict on success.
    Raises ValueError with a descriptive message on any failure.

    No database lookup is performed — callers must decide whether to hydrate
    a user object from the returned claims.
    """
    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".", 2)
    except ValueError as exc:
        raise ValueError("Malformed token: expected three dot-separated segments") from exc

    signing_input = f"{encoded_header}.{encoded_payload}"
    expected_sig = hmac.new(
        secret.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    provided_sig = _b64url_decode(encoded_signature)
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise ValueError("Invalid token signature")

    header = json.loads(_b64url_decode(encoded_header).decode("utf-8"))
    if header.get("alg") != JWT_ALGORITHM:
        raise ValueError(f"Unsupported algorithm: {header.get('alg')!r}")

    payload = json.loads(_b64url_decode(encoded_payload).decode("utf-8"))
    exp = payload.get("exp")
    if not isinstance(exp, int):
        raise ValueError("Token missing expiry claim")
    if int(datetime.now(timezone.utc).timestamp()) >= exp:
        raise ValueError("Token has expired")

    return payload
