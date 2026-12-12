"""Calling a model for one turn, through OpenRouter's chat completions API.

The API key is read from the environment on the server and goes only into the
`Authorization` header of requests to OpenRouter. It is never logged, never put
in an error message and never returned to a player: errors carry only the HTTP
status and a short message, with the key scrubbed out in case a provider ever
echoes it.

The server uses this small client rather than Inspect because a game turn is one
request with a deadline, not an evaluation.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .rulesets import TAX_TURN_DESCRIPTION, TAX_TURN_PARAMETERS

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def turn_tool(description: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """A model seat's one tool, `take_turn`, with its rule set's description and form."""
    return {
        "type": "function",
        "function": {"name": "take_turn", "description": description, "parameters": parameters},
    }


# The tax table's take_turn, from the shared definition in `rulesets.py`. Rules never change
# during a server match, so unlike the benchmark's take_turn there are no votes or
# proposals: those go on the ballot for the next rule patch. A colony match's tool comes
# from its rule set (`rulesets.ColonyRules`), with the build tree's upgrade ids.
TAKE_TURN = turn_tool(TAX_TURN_DESCRIPTION, TAX_TURN_PARAMETERS)


@dataclass
class Reply:
    """One model call's outcome. `args` is the take_turn call, if the model made one."""

    args: dict[str, Any] | None = None
    message: dict[str, Any] = field(default_factory=dict)  # the assistant message, for the seat's history
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None
    reasoning: str | None = None  # the provider's reasoning text, if it sent one; kept out of the history


def _first_json_object(text: str) -> dict[str, Any] | None:
    """A take_turn call written as JSON in the reply text, for models that don't call tools."""
    for m in re.finditer(r"\{", text or ""):
        depth = 0
        for j in range(m.start(), len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                try:
                    obj = json.loads(text[m.start() : j + 1])
                except ValueError:
                    break
                if isinstance(obj, dict) and "declared_main" in obj:
                    return obj
                break
    return None


def parse_reply(body: dict[str, Any]) -> Reply:
    usage = body.get("usage") or {}
    reply = Reply(prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"))
    try:
        msg = body["choices"][0]["message"] or {}
    except (KeyError, IndexError, TypeError):
        reply.error = "the reply had no message"
        return reply
    reply.message = {k: msg[k] for k in ("role", "content", "tool_calls") if msg.get(k) is not None}
    reply.message.setdefault("role", "assistant")
    if isinstance(msg.get("reasoning"), str) and msg["reasoning"].strip():
        reply.reasoning = msg["reasoning"]
    for call in msg.get("tool_calls") or []:
        fn = call.get("function") or {}
        if fn.get("name") == "take_turn":
            raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except ValueError:
                reply.error = "take_turn arguments were not valid JSON"
                return reply
            if isinstance(args, dict):
                reply.args = args
                return reply
    reply.args = _first_json_object(msg.get("content") or "")
    if reply.args is None:
        reply.error = "the model did not call take_turn"
    return reply


class OpenRouterClient:
    def __init__(self, api_key: str | None = None, url: str = OPENROUTER_URL) -> None:
        self._key = api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY", "")
        self.url = url

    def __repr__(self) -> str:  # never show the key
        return f"OpenRouterClient(url={self.url!r}, key={'set' if self._key else 'missing'})"

    @property
    def has_key(self) -> bool:
        return bool(self._key)

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "[key]") if self._key else text

    def call(
        self,
        slug: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        timeout: float,
        tool: dict[str, Any] | None = None,
    ) -> Reply:
        """One turn: the model gets `tool` (the tax table's take_turn unless given)."""
        if not self._key:
            return Reply(error="no OpenRouter key on the server")
        body, error = self.chat(slug, messages, [tool or TAKE_TURN], max_tokens, timeout)
        return parse_reply(body) if body is not None else Reply(error=error)

    def chat(
        self,
        slug: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
        timeout: float,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """One chat completion with any tools. Returns OpenRouter's reply body, or an error
        with the key scrubbed out. The MCP agent (`alignment_bench.mcp.agent`) uses this
        with the tools an MCP server lists."""
        if not self._key:
            return None, "no OpenRouter key set"
        body = {
            "model": slug,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
                "X-Title": "alignment-bench game server",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp), None
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = str((json.loads(exc.read() or b"{}").get("error") or {}).get("message", ""))
            except (ValueError, AttributeError):
                pass
            return None, self._scrub(f"HTTP {exc.code} {detail}".strip())[:200]
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return None, self._scrub(f"{type(exc).__name__}: {exc}")[:200]
