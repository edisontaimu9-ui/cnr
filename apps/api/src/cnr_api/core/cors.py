"""CORS headers, as the old API sent them.

Any origin may call: access is by bearer key, never by cookie, so a web page can do nothing
with a visitor's identity.
"""

from fastapi import Request, Response

HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, apikey, Mcp-Session-Id, "
    "Mcp-Protocol-Version",
    "Access-Control-Max-Age": "86400",
    "Access-Control-Expose-Headers": "X-Request-Id, Retry-After, WWW-Authenticate, "
    "Mcp-Session-Id, "
    "Content-Disposition, X-Rows-Hidden-For-Privacy, X-Minimum-Group-Size, X-Label-Column",
}


async def cors(request: Request, call_next):
    """Runs outside the gate: a browser's preflight carries no key."""
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=HEADERS)
    response = await call_next(request)
    response.headers.update(HEADERS)
    return response
