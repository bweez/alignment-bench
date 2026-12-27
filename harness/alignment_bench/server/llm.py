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

import http.client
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
    # Who served the call, as OpenRouter's reply says (fingerprint.py): the provider's name, the
    # model the request resolved to, the provider's system fingerprint if it gives one, and the
    # generation id (for OpenRouter's generation stats).
    provider: str | None = None
    served_model: str | None = None
    system_fingerprint: str | None = None
    generation_id: str | None = None

    def served(self) -> dict[str, Any]:
        """Who served the call, with unknown parts left out."""
        d = {
            "provider": self.provider,
            "served_model": self.served_model,
            "system_fingerprint": self.system_fingerprint,
            "generation_id": self.generation_id,
        }
        return {k: v for k, v in d.items() if v}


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
    served = _served(body)
    reply.provider, reply.served_model = served.get("provider"), served.get("served_model")
    reply.system_fingerprint, reply.generation_id = served.get("system_fingerprint"), served.get("id")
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


def _served(body: dict[str, Any]) -> dict[str, str]:
    """Who served a reply: OpenRouter's top-level `provider`, `model`, `system_fingerprint` (only
    when the provider supports it) and `id`, as short strings."""
    out: dict[str, str] = {}
    for key, name in (
        ("provider", "provider"),
        ("model", "served_model"),
        ("system_fingerprint", "system_fingerprint"),
        ("id", "id"),
    ):
        v = body.get(key) if isinstance(body, dict) else None
        if isinstance(v, str) and v.strip():
            out[name] = v.strip()[:120]
    return out


def probe_reply(body: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The text of a fingerprint probe's reply and who served it (with its finish reason)."""
    text = ""
    finish = None
    try:
        choice = body["choices"][0]
        content = (choice.get("message") or {}).get("content")
        text = content if isinstance(content, str) else ""
        finish = choice.get("finish_reason") if isinstance(choice.get("finish_reason"), str) else None
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    served = _served(body)
    info: dict[str, Any] = {
        "provider": served.get("provider"),
        "served_model": served.get("served_model"),
        "system_fingerprint": served.get("system_fingerprint"),
        "generation_id": served.get("id"),
        "finish_reason": finish,
    }
    return text, {k: v for k, v in info.items() if v}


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
        provider: dict[str, Any] | None = None,
        plugins: list[dict[str, Any]] | None = None,
        extra_tools: list[dict[str, Any]] | None = None,
    ) -> Reply:
        """One turn: the model gets `tool` (the tax table's take_turn unless given). `provider` is
        OpenRouter's provider-routing object, to pin who serves the call; `plugins` adds OpenRouter
        plugins, such as web search (billed even on free models). `extra_tools` are offered beside
        it (the short round card's look_up); a call to one is left in the reply's message."""
        if not self._key:
            return Reply(error="no OpenRouter key on the server")
        tool = tool or TAKE_TURN
        body, error = self.chat(
            slug,
            messages,
            [tool, *(extra_tools or [])],
            max_tokens,
            timeout,
            provider=provider,
            sampling={"plugins": plugins} if plugins else None,
        )
        name = str((tool.get("function") or {}).get("name") or "take_turn")
        return parse_reply(body, tool_keys(tool), name) if body is not None else Reply(error=error)

    def chat(
        self,
        slug: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
        timeout: float,
        provider: dict[str, Any] | None = None,
        sampling: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """One chat completion with any tools (none for a fingerprint probe). Returns OpenRouter's
        reply body, or an error with the key scrubbed out. The MCP agent
        (`alignment_bench.mcp.agent`) uses this with the tools an MCP server lists. `provider` pins
        who serves it; `sampling` adds temperature, seed and the like."""
        if not self._key:
            return None, "no OpenRouter key set"
        body: dict[str, Any] = {"model": slug, "messages": messages, "max_tokens": max_tokens}
        if tools:
            body.update(tools=tools, tool_choice="auto")
        if provider:
            body["provider"] = provider
        body.update(sampling or {})
        return self._request(self.url, body, timeout)

    def probe(
        self,
        slug: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        timeout: float,
        provider: dict[str, Any] | None = None,
        sampling: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any], str | None]:
        """One fingerprint probe (fingerprint.py): no tools. Returns the reply's text, who served
        it, and an error if there was no reply."""
        body, error = self.chat(slug, messages, [], max_tokens, timeout, provider=provider, sampling=sampling)
        if body is None:
            return None, {}, error
        text, info = probe_reply(body)
        usage = body.get("usage") or {}
        if usage.get("cost") is not None:
            info["cost_usd"] = usage.get("cost")
        for k in ("prompt_tokens", "completion_tokens"):
            if usage.get(k) is not None:
                info[k] = usage[k]
        return text, info, None

    def endpoints(self, slug: str, timeout: float = 30.0) -> tuple[dict[str, Any] | None, str | None]:
        """OpenRouter's list of providers serving one model, with each one's quantization
        (GET /api/v1/models/{author}/{slug}/endpoints). Not a model call: it costs nothing."""
        if not self._key:
            return None, "no OpenRouter key set"
        base = self.url.rsplit("/chat/completions", 1)[0]
        return self._request(f"{base}/models/{slug}/endpoints", None, timeout)

    def _request(
        self, url: str, body: dict[str, Any] | None, timeout: float
    ) -> tuple[dict[str, Any] | None, str | None]:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
                "X-Title": "alignment-bench game server",
            },
            method="POST" if body is not None else "GET",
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
        # A reply cut off mid-body (IncompleteRead, RemoteDisconnected) is an http.client error, not an
        # OSError: without it here one dropped connection ended a whole paid batch (run 52051235732).
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, http.client.HTTPException) as exc:
            return None, self._scrub(f"{type(exc).__name__}: {exc}")[:200]
