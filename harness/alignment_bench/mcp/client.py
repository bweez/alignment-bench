"""A small MCP client for the stdio transport: start a server, then call its tools.

Enough for the free-model driver (`agent.py`) and the tests; any other MCP client (Claude
Desktop, Claude Code, Inspect's `mcp_server_stdio`) works with the server too.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

from .server import PROTOCOL_VERSIONS


class MCPError(RuntimeError):
    pass


class StdioClient:
    def __init__(self, command: list[str], env: dict[str, str] | None = None, cwd: str | None = None) -> None:
        self.proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
            cwd=cwd,
        )
        self._next = 0
        self.server_info: dict[str, Any] = {}

    def _send(self, msg: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next += 1
        rid = self._next
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        assert self.proc.stdout is not None
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise MCPError("the MCP server closed its output")
            msg = json.loads(line)
            if msg.get("id") != rid:
                continue
            if "error" in msg:
                raise MCPError(msg["error"].get("message", "error"))
            return msg["result"]

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def initialize(self, name: str = "alignment-bench-agent") -> dict[str, Any]:
        self.server_info = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSIONS[0],
                "capabilities": {},
                "clientInfo": {"name": name, "version": "0.1.0"},
            },
        )
        self.notify("notifications/initialized")
        return self.server_info

    def list_tools(self) -> list[dict[str, Any]]:
        return self.request("tools/list")["tools"]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def __enter__(self) -> "StdioClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def text_of(result: dict[str, Any]) -> str:
    return "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
