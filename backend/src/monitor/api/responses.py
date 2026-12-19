"""Shared HTTP response headers and credentials, independent of route policy."""

import json

from starlette.responses import Response

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
}


def response(
    request, status, body, content_type="application/json; charset=utf-8", extra=None
):
    headers = {
        **SECURITY_HEADERS,
        "Content-Type": content_type,
        "Content-Length": str(len(body)),
        **(extra or {}),
    }
    return Response(
        b"" if request.method == "HEAD" else body, status_code=status, headers=headers
    )


def json_response(request, status, data):
    return response(
        request,
        status,
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"),
    )


def error(request, status, message):
    return json_response(request, status, {"error": message})


def authorization(request):
    values = request.headers.getlist("authorization")
    return values[0] if len(values) == 1 else ""
