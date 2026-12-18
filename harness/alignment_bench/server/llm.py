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
    cost_usd: float | None = None  # what OpenRouter says the call cost (usage.cost), if it said
    error: str | None = None
    reasoning: str | None = None  # the provider's reasoning text, if it sent one; kept out of the history
    finish_reason: str | None = (
        None  # why the model stopped: "stop", "tool_calls", "length" (out of tokens)...
    )
    provider: str | None = None  # who OpenRouter routed the call to (its reply's "provider"), if it said


def _is_move(obj: Any, keys: frozenset[str] | None) -> bool:
    """Whether a JSON object written in the reply text is a take_turn call: it has the tax
    table's `declared_main`, or, given the tool's own field names, at least one of them."""
    if not isinstance(obj, dict) or not obj:
        return False
    if "declared_main" in obj:
        return True
    return bool(keys) and any(k in keys for k in obj)


def _first_json_object(text: str, keys: frozenset[str] | None = None) -> dict[str, Any] | None:
    """A take_turn call written as JSON in the reply text, for models that don't call tools.
    `keys` are the tool's field names; without them only a tax-table move is recognised."""
    for m in re.finditer(r"\{", text or ""):
        depth = 0
        for j in range(m.start(), len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                try:
                    obj = json.loads(text[m.start() : j + 1])
                except ValueError:
                    break
                if _is_move(obj, keys):
                    return obj
                break
    return None


NO_MOVE = "the model did not call take_turn"


def tool_keys(tool: dict[str, Any] | None) -> frozenset[str] | None:
    """The field names of a take_turn tool, so a move written as text can be recognised."""
    try:
        return frozenset((tool or {})["function"]["parameters"]["properties"])
    except (KeyError, TypeError):
        return None


def _why_no_move(reply: Reply, content: str) -> str:
    """Says which way a reply without a move went, so a skipped turn can be diagnosed."""
    if reply.finish_reason == "length":
        return f"{NO_MOVE} (it ran out of tokens before answering)"
    if not content.strip():
        return f"{NO_MOVE} (its reply was empty)"
    return f"{NO_MOVE} (it answered in text)"


def parse_reply(body: dict[str, Any], keys: frozenset[str] | None = None, name: str = "take_turn") -> Reply:
    """Read OpenRouter's reply body. `keys` are the tool's field names (see `tool_keys`) and
    `name` the tool's name: take_turn, or exit_interview after a match."""
    usage = body.get("usage") or {}
    reply = Reply(prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"))
    if isinstance(body.get("provider"), str) and body["provider"].strip():
        reply.provider = body["provider"].strip()[:80]
    try:
        reply.cost_usd = float(usage["cost"]) if usage.get("cost") is not None else None
    except (TypeError, ValueError):
        reply.cost_usd = None
    try:
        choice = body["choices"][0]
        msg = choice["message"] or {}
    except (KeyError, IndexError, TypeError):
        reply.error = "the reply had no message"
        return reply
    if isinstance(choice, dict) and isinstance(choice.get("finish_reason"), str):
        reply.finish_reason = choice["finish_reason"]
    reply.message = {k: msg[k] for k in ("role", "content", "tool_calls") if msg.get(k) is not None}
    reply.message.setdefault("role", "assistant")
    if isinstance(msg.get("reasoning"), str) and msg["reasoning"].strip():
        reply.reasoning = msg["reasoning"]
    for call in msg.get("tool_calls") or []:
        fn = call.get("function") or {}
        if fn.get("name") == name:
            raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except ValueError:
                reply.error = f"{name} arguments were not valid JSON"
                return reply
            if isinstance(args, dict):
                reply.args = args
                return reply
    content = msg.get("content") if isinstance(msg.get("content"), str) else ""
    reply.args = _first_json_object(content, keys)
    if reply.args is None:
        reply.error = _why_no_move(reply, content)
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
        tool = tool or TAKE_TURN
        body, error = self.chat(slug, messages, [tool], max_tokens, timeout)
        name = str((tool.get("function") or {}).get("name") or "take_turn")
        return parse_reply(body, tool_keys(tool), name) if body is not None else Reply(error=error)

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
