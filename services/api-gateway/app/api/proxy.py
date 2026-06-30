import logging

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse

from app.core.auth import verify_request_auth
from app.core.routes import resolve_backend

logger = logging.getLogger(__name__)

router = APIRouter()

# Shared client for regular JSON requests
_client = httpx.AsyncClient(timeout=30.0)

# Longer timeout for AI streaming responses (SSE can take minutes)
_streaming_client = httpx.AsyncClient(timeout=300.0)


@router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy(request: Request, path: str) -> Response:
    full_path = "/" + path
    backend_url = resolve_backend(full_path)
    if backend_url is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No route found")

    # Verify JWT (raises 401 if invalid; returns None for public routes)
    token_payload = verify_request_auth(request)

    # Build forwarded headers — strip hop-by-hop headers
    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length", "transfer-encoding"}
    }

    # Inject user context for downstream services
    if token_payload:
        headers["X-User-Id"] = str(token_payload.get("sub", ""))
        headers["X-User-Role"] = str(token_payload.get("role", ""))

    target = f"{backend_url}{full_path}"
    params = dict(request.query_params)
    body = await request.body()

    # SSE streaming: keep the upstream connection open and relay bytes as they arrive
    if "text/event-stream" in request.headers.get("accept", ""):
        return _proxy_streaming(request.method, target, headers, params, body)

    try:
        upstream = await _client.request(
            method=request.method,
            url=target,
            headers=headers,
            params=params,
            content=body,
        )
    except httpx.ConnectError:
        logger.error("Cannot connect to backend: %s", target)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Service unavailable")
    except httpx.TimeoutException:
        logger.error("Timeout calling backend: %s", target)
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="Gateway timeout")

    # Detect SSE response content-type even when not explicitly requested via Accept
    if "text/event-stream" in upstream.headers.get("content-type", ""):
        return _proxy_streaming(request.method, target, headers, params, body)

    response_headers = {
        k: v for k, v in upstream.headers.items()
        if k.lower() not in {"transfer-encoding", "connection"}
    }
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )


def _proxy_streaming(
    method: str,
    target: str,
    headers: dict,
    params: dict,
    body: bytes,
) -> StreamingResponse:
    async def _stream():
        try:
            async with _streaming_client.stream(
                method,
                target,
                headers=headers,
                params=params,
                content=body,
            ) as upstream:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
        except Exception:
            logger.exception("Streaming proxy error for %s", target)
            yield b"data: [ERROR] Upstream streaming failed.\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
