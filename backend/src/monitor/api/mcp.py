"""Streamable HTTP binding for the opt-in, machine-only MCP endpoint."""

import asyncio
import ipaddress

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..auth import matches_bearer
from ..config import valid_token
from ..mcp.protocol import handle_request
from .responses import authorization, error, json_response, response

MAX_MESSAGE = 64 * 1024
MCP_HEADERS = ("mcp-protocol-version", "mcp-method", "mcp-name")


def _loopback(client):
    if client is None:
        return False
    try:
        return ipaddress.ip_address(client.host).is_loopback
    except ValueError:
        return False


def register_mcp(app, service, token, viewer_token, local_only=False):
    if (
        not valid_token(token)
        or token == viewer_token
        or service.nodes.uses_token(token)
    ):
        raise ValueError("MCP 需要独立的有效令牌")

    @app.api_route("/mcp", methods=["POST", "GET", "HEAD", "DELETE"])
    async def mcp(request: Request):
        # Proxy header processing is disabled. Trust only the transport peer.
        if local_only and not _loopback(request.client):
            return error(request, 403, "MCP requires a loopback connection")
        headers = request.headers
        # This server supports non-browser clients only, with no CORS or cookies.
        if "origin" in headers:
            return error(request, 403, "Browser origins are not allowed")
        if not matches_bearer(token, authorization(request)):
            return response(
                request,
                401,
                b'{"error":"MCP authentication required"}',
                extra={"WWW-Authenticate": 'Bearer realm="cluster-lens-mcp"'},
            )
        if request.method != "POST":
            return response(request, 405, b"", extra={"Allow": "POST"})
        if request.scope["query_string"] or any(
            len(headers.getlist(key)) > 1 for key in MCP_HEADERS
        ):
            return error(request, 400, "Invalid MCP request")
        if (
            headers.get("content-type", "").partition(";")[0].strip().lower()
            != "application/json"
            or headers.get("content-encoding", "identity").lower() != "identity"
        ):
            return error(request, 415, "Expected uncompressed application/json")
        accepts = {
            part.partition(";")[0].strip().lower()
            for part in headers.get("accept", "*/*").split(",")
        }
        if not {"application/json", "application/*", "*/*"}.intersection(accepts):
            return error(request, 406, "Expected support for JSON responses")
        length = headers.get("content-length")
        if length is not None and (
            len(length) > 10 or not length.isdecimal() or int(length) > MAX_MESSAGE
        ):
            return error(request, 413, "MCP request too large")
        body = bytearray()
        try:
            async with asyncio.timeout(10):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_MESSAGE:
                        return error(request, 413, "MCP request too large")
                    body.extend(chunk)
        except TimeoutError:
            return error(request, 408, "MCP request timed out")
        except ClientDisconnect:
            return error(request, 400, "Incomplete MCP request")

        def dispatch():
            status, result = handle_request(service, body, headers)
            if result is None:
                return response(request, status, b"")
            return json_response(request, status, result)

        return await run_in_threadpool(dispatch)
