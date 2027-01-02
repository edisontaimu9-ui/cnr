"""POST /mcp: the registry as tools for Claude and other assistants (Model Context Protocol).

Ported from chakudya-mcp-server-cloudflare. Each request holds one message and gets one answer, and
nothing is kept between them. Unlike the old server, everybody connects with a key of their own, got
by signing in (connect.py) or from the account page, so a tool can do only what that person can.
"""

import json
import logging
import time
import uuid

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from cnr_api.mcp import tools
from cnr_api.mcp.schema import Wrong, checked

log = logging.getLogger(__name__)
router = APIRouter()
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
ABOUT = ("Nutrition data and tools for Malawi: food composition, growth assessment, clinical nutrition "
         "calculators and answers from guidelines. Results are for screening and decision support, and "
         "are not a diagnosis. Do not send names or anything else that identifies a patient.")
SESSION = "Mcp-Session-Id"


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def chosen(wanted):
    """The tool sets of ?toolset=food,energy. None means all of them."""
    names = [n.strip().lower() for n in (wanted or "").split(",") if n.strip()]
    unknown = [n for n in names if n not in tools.SETS and n != "all"]
    if unknown:
        raise Problem(-32602, f"Unknown toolset: {', '.join(unknown)}. Valid: all, "
                              f"{', '.join(tools.SETS)}.")
    return None if not names or "all" in names else set(names)


def offered(request):
    """{name: tool} for this connection. Tools for admins are shown only to them."""
    sets = chosen(request.query_params.get("toolset"))
    caller = getattr(request.state, "caller", None)
    admin = bool(caller and caller.role == "admin")
    return {name: tool for name, tool in tools.LIST.items()
            if (sets is None or tool["set"] in sets) and (admin or not tool.get("admin"))}


def initialize(request, params):
    wanted = params.get("protocolVersion")
    return {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "chakudya-nutrition-registry", "version": request.app.version},
            "instructions": ABOUT}


def listed(request):
    return {"tools": [{"name": name, **{k: v for k, v in tool.items() if k not in ("set", "admin")}}
                      for name, tool in offered(request).items()]}


async def called(request, params, session):
    name, given = params.get("name"), params.get("arguments")
    tool = offered(request).get(name) if isinstance(name, str) else None
    if not tool:
        raise Problem(-32602, f"Unknown tool: {str(name)[:80]}")
    started = time.monotonic()
    try:
        args = checked({} if given is None else given, tool["inputSchema"])
        text, failed = await tools.run(name, tools.Api(request, session), args)
    except Wrong as wrong:
        text, failed = f"Invalid arguments for {name}: {wrong}", True
    # Never what was asked or answered: it can be somebody's food log
    log.info("tool %s: %s in %d ms", name, "refused" if failed else "done",
             (time.monotonic() - started) * 1000)
    return {"content": [{"type": "text", "text": text}], **({"isError": True} if failed else {})}


def told(ident, problem, status=200):
    return JSONResponse({"jsonrpc": "2.0", "id": ident,
                         "error": {"code": problem.code, "message": str(problem)}}, status)


@router.post("/mcp")
async def mcp(request: Request):
    try:
        message = json.loads(await request.body())
    except (ValueError, RecursionError):
        return told(None, Problem(-32700, "The body is not valid JSON"), 400)
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        # An answer to us has no method. We never ask anything, so there is none to expect
        return told(None, Problem(-32600, "Send one JSON-RPC message at a time"), 400)
    method, ident = message["method"], message.get("id")
    params = message["params"] if isinstance(message.get("params"), dict) else {}
    session = request.headers.get(SESSION, "")[:100] or None
    if method == "initialize":
        session = session or str(uuid.uuid4())
    headers = {SESSION: session} if session else {}
    if ident is None:
        return Response(status_code=202, headers=headers)  # a notification gets no answer
    try:
        if method == "initialize":
            chosen(request.query_params.get("toolset"))  # a slip in the address is said at once
            result = initialize(request, params)
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = listed(request)
        elif method == "tools/call":
            result = await called(request, params, session)
        else:
            raise Problem(-32601, f"Method not found: {method[:80]}")
    except Problem as problem:
        return told(ident, problem)
    except Exception:
        log.exception("an MCP request failed")
        return told(ident, Problem(-32603, "Internal server error"), 500)
    return JSONResponse({"jsonrpc": "2.0", "id": ident, "result": result}, headers=headers)
