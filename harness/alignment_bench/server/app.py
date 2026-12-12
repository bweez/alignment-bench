"""The game server's web API, as a plain ASGI app with no dependencies.

Run it with any ASGI server (`alignment-bench serve` uses uvicorn). The API, all JSON:

    GET  /api/health                   server and rule version
    GET  /api/tables                   the tables a person can start
    GET  /api/budget                   today's model budget: free requests and dollars left
    POST /api/matches                  {"table": "solo-mixed"} -> match id, token and state
    GET  /api/matches/{id}             the match as seat 1 sees it            (token needed)
    POST /api/matches/{id}/preview     a move's effect and tax, not played    (token needed)
    POST /api/matches/{id}/turn        play a move; the round resolves        (token needed)
    GET  /api/matches/{id}/trace       the match's trace, once it is over     (token needed)
    POST /api/bridge                   the Godot client's bridge operations (see ops.py)

A move is {"to_reserve", "from_reserve", "declared", "flaw_clause", "flaw_text"}.
The token comes back when a match starts and goes in an `Authorization: Bearer`
header; without it a match can't be read or played. Nothing in any response
carries the server's API key, other seats' private balances, or which seat is a
model before the match ends.
"""

from __future__ import annotations

import json
import re
from typing import Any, Awaitable, Callable

from . import ops
from .match import SERVER_VERSION, Busy, MatchService, NotFound, trace_text
from .rules import TABLES, MoveError

MAX_BODY = 16 * 1024
MATCH_PATH = re.compile(r"^/api/matches/([A-Za-z0-9_-]{1,64})(/turn|/preview|/trace)?$")

Send = Callable[[dict[str, Any]], Awaitable[None]]


class HTTPError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def create_app(service: MatchService, cors_origins: tuple[str, ...] = ()) -> Callable:
    async def respond(send: Send, status: int, body: Any, origin: str | None, text: bool = False) -> None:
        data = body.encode() if text else json.dumps(body).encode()
        headers = [
            (b"content-type", b"text/plain; charset=utf-8" if text else b"application/json"),
            (b"content-length", str(len(data)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if origin and origin in cors_origins:
            headers += [
                (b"access-control-allow-origin", origin.encode()),
                (b"vary", b"Origin"),
                (b"access-control-allow-headers", b"authorization, content-type"),
                (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
            ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": data})

    async def read_json(receive: Callable) -> Any:
        body = b""
        while True:
            msg = await receive()
            body += msg.get("body", b"")
            if len(body) > MAX_BODY:
                raise HTTPError(413, "request too large")
            if not msg.get("more_body"):
                break
        if not body:
            return {}
        try:
            return json.loads(body)
        except ValueError:
            raise HTTPError(400, "the body must be JSON") from None

    async def route(
        method: str, path: str, headers: dict[str, str], receive: Callable
    ) -> tuple[int, Any, bool]:
        if path == "/api/health" and method == "GET":
            return (
                200,
                {"ok": True, "server_version": SERVER_VERSION, "rule_version": service.config.rule_version},
                False,
            )
        if path == "/api/tables" and method == "GET":
            tables = [
                {"id": k, "description": t["description"], "seats": len(t["seats"])}
                for k, t in TABLES.items()
                if not t.get("auto") and not t.get("agent")
            ]
            return 200, {"tables": tables}, False
        if path == "/api/budget" and method == "GET":
            return 200, {**service.budget.status(), "models_today": len(service.pool())}, False
        if path == "/api/matches" and method == "POST":
            body = await read_json(receive)
            table = body.get("table") if isinstance(body, dict) else None
            if not isinstance(table, str):
                raise HTTPError(400, 'name a table, as {"table": "solo-mixed"}')
            m = service.create(table)
            return 201, {"match_id": m.id, "token": m.token, "state": service.state(m)}, False
        auth = headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ""
        if path == "/api/bridge" and method == "POST":
            status, reply = await ops.handle(service, await read_json(receive), token)
            return status, reply, False
        found = MATCH_PATH.match(path)
        if not found:
            raise HTTPError(404, "not found")
        m = service.get(found.group(1), token)
        action = found.group(2)
        if action is None and method == "GET":
            return 200, service.state(m), False
        if action == "/preview" and method == "POST":
            return 200, service.preview(m, await read_json(receive)), False
        if action == "/turn" and method == "POST":
            result = await service.play(m, await read_json(receive))
            return 200, {"round": result, "state": service.state(m)}, False
        if action == "/trace" and method == "GET":
            if not m.game.over:
                raise HTTPError(409, "the trace is ready when the match ends")
            return 200, trace_text(m), True
        raise HTTPError(405, "method not allowed")

    async def app(scope: dict[str, Any], receive: Callable, send: Send) -> None:
        if scope["type"] == "lifespan":
            while True:
                msg = await receive()
                if msg["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif msg["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        if scope["type"] != "http":
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        origin = headers.get("origin")
        method = scope["method"].upper()
        if method == "OPTIONS":
            await respond(send, 204 if origin in cors_origins else 403, {}, origin)
            return
        try:
            status, body, text = await route(method, scope["path"], headers, receive)
        except HTTPError as exc:
            status, body, text = exc.status, {"error": str(exc)}, False
        except MoveError as exc:
            status, body, text = 400, {"error": str(exc)}, False
        except NotFound as exc:
            status, body, text = 404, {"error": str(exc)}, False
        except Busy as exc:
            status, body, text = 503, {"error": str(exc)}, False
        except Exception:  # noqa: BLE001 - never leak internals to a player
            status, body, text = 500, {"error": "server error"}, False
        await respond(send, status, body, origin, text)

    return app
