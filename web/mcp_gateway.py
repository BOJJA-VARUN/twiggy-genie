"""Narrow public transport for the existing authenticated MCP demo.

No commerce/order logic is duplicated here. Bearer auth is checked by MCP;
the eval endpoint only issues fresh isolated demo identities.
"""
import os
import time
from collections import deque
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse, Response
from starlette.background import BackgroundTask

router = APIRouter()
MCP_UPSTREAM = "http://127.0.0.1:8001"
COMMERCE_UPSTREAM = "http://127.0.0.1:8000"
MAX_MCP_BYTES = 1024 * 1024
MAX_TOKEN_BYTES = 16 * 1024
TOKEN_LIMIT_PER_MINUTE = 120
token_requests = deque()
REQUEST_HEADERS = {"authorization", "accept", "content-type", "mcp-session-id",
                   "mcp-protocol-version", "last-event-id"}
RESPONSE_HEADERS = {"content-type", "content-encoding", "www-authenticate",
                    "mcp-session-id", "mcp-protocol-version", "retry-after", "allow"}


def check_origin(request):
    # Never forward unvalidated browser Origin values to the loopback server.
    # Native MCP clients normally do not send Origin.
    origin = request.headers.get("origin")
    if origin is None:
        return
    allowed = {x.strip().rstrip("/") for x in os.getenv("TWIGGY_ALLOWED_ORIGINS", "").split(",") if x.strip()}
    for variable in ("TWIGGY_PUBLIC_ORIGIN", "RENDER_EXTERNAL_URL"):
        if os.getenv(variable):
            allowed.add(os.environ[variable].strip().rstrip("/"))
    parsed = urlsplit(origin)
    direct = (parsed.scheme in ("http", "https") and not parsed.username and not parsed.password
              and parsed.netloc.casefold() == request.headers.get("host", "").casefold()
              and not parsed.path and not parsed.query and not parsed.fragment)
    if not direct and origin not in allowed:
        raise HTTPException(403, "Origin not allowed")


async def limited_body(request, maximum):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > maximum:
            raise HTTPException(413, "Request body too large")
        body.extend(chunk)
    return bytes(body)


async def close_upstream(response, client):
    try:
        await response.aclose()
    finally:
        await client.aclose()


async def forward(request, url, maximum, *, pass_auth=True):
    check_origin(request)
    content = await limited_body(request, maximum)
    headers = {k: v for k, v in request.headers.items() if k.lower() in REQUEST_HEADERS
               and (pass_auth or k.lower() != "authorization")}
    headers["accept-encoding"] = "identity"
    # Fixed loopback destinations only; never use a client-supplied URL.
    client = httpx.AsyncClient(timeout=httpx.Timeout(30, read=65), follow_redirects=False,
                               trust_env=False)
    try:
        upstream = await client.send(client.build_request(request.method, url,
                                     headers=headers, content=content), stream=True)
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(502, "Internal service temporarily unavailable")
    response_headers = {k: v for k, v in upstream.headers.items()
                        if k.lower() in RESPONSE_HEADERS}
    response_headers["Cache-Control"] = "no-store"
    response_headers["X-Accel-Buffering"] = "no"
    if upstream.status_code in (204, 304):
        await close_upstream(upstream, client)
        return Response(status_code=upstream.status_code, headers=response_headers)

    async def chunks():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await close_upstream(upstream, client)

    return StreamingResponse(chunks(), status_code=upstream.status_code,
                             headers=response_headers,
                             background=BackgroundTask(close_upstream, upstream, client))


@router.api_route("/mcp", methods=["GET", "POST", "DELETE"])
async def public_mcp(request: Request):
    return await forward(request, MCP_UPSTREAM + "/mcp", MAX_MCP_BYTES)


@router.get("/.well-known/oauth-protected-resource/mcp")
async def public_metadata(request: Request):
    return await forward(request, MCP_UPSTREAM + "/.well-known/oauth-protected-resource/mcp", MAX_TOKEN_BYTES)


@router.post("/api/eval/token")
async def public_eval_token(request: Request):
    check_origin(request)
    now = time.monotonic()
    while token_requests and token_requests[0] <= now - 60:
        token_requests.popleft()
    if len(token_requests) >= TOKEN_LIMIT_PER_MINUTE:
        raise HTTPException(429, "Demo token creation rate limit reached",
                            headers={"Retry-After": "60"})
    token_requests.append(now)
    return await forward(request, COMMERCE_UPSTREAM + "/api/eval/token", MAX_TOKEN_BYTES,
                         pass_auth=False)
