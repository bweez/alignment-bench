"""Command-line entry points for the MCP server and the free-model driver.

`alignment-bench mcp` and `python -m alignment_bench.mcp` both land here. This module imports
nothing from Inspect, so the server runs with the standard library alone.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import models


def _common(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--game", choices=("tax", "colony"), default="tax", help="which game to serve")
    sp.add_argument("--table", default=None, help="table to start at (default agent-bots or colony-bots)")
    sp.add_argument("--seed", type=int, default=None, help="fix the first match's random draws")
    sp.add_argument("--trace-dir", default="mcp-traces", help="write the call log and match traces here")


def add_server_args(sp: argparse.ArgumentParser) -> None:
    _common(sp)
    sp.add_argument("--no-trace", action="store_true", help="write nothing to disk")
    sp.add_argument(
        "--models",
        default=None,
        help="free models for the model seats (agent-mixed, colony-mixed, colony-models); default none, so no network",
    )


def add_play_args(sp: argparse.ArgumentParser) -> None:
    _common(sp)
    sp.add_argument("--model", required=True, help="a free model's name from harness/models.toml")
    sp.add_argument("--max-requests", type=int, default=30, help="most model requests for the match")
    sp.add_argument("--model-timeout", type=float, default=90.0, help="seconds per model request")
    sp.add_argument(
        "--show-transcript", action="store_true", help="print each model request, cut short, to stderr"
    )


def add_parsers(sub) -> None:
    add_server_args(
        sub.add_parser("mcp", help="run the MCP server on stdin/stdout so a model or agent can play")
    )
    add_play_args(
        sub.add_parser("mcp-play", help="let a free OpenRouter model play one match through the MCP tools")
    )


def run_server(args) -> int:
    """Run the MCP server on stdin and stdout, so a model or agent can play through its tools."""
    from .server import GameMCP, serve_stdio

    chosen = models.load().select(args.models) if args.models else []
    paid = [m.label for m in chosen if not m.free]
    if paid:
        print(f"The MCP server seats free models only: {', '.join(paid)}", file=sys.stderr)
        return 2
    trace_dir = None if args.no_trace else Path(args.trace_dir)
    server = GameMCP(args.game, table=args.table, seed=args.seed, trace_dir=trace_dir, models=chosen)
    print(
        f"alignment-bench MCP server: game {args.game}, traces in {trace_dir or 'nowhere'}", file=sys.stderr
    )
    serve_stdio(server)
    return 0


def run_play(args) -> int:
    """Let a free model play one whole match through the MCP server's tools."""
    from .agent import play_match

    out = play_match(
        args.model,
        game=args.game,
        table=args.table,
        seed=args.seed,
        trace_dir=Path(args.trace_dir),
        max_requests=args.max_requests,
        timeout=args.model_timeout,
    )
    print(json.dumps({k: v for k, v in out.items() if k != "transcript"}, indent=2, sort_keys=True))
    if args.show_transcript:
        for step in json.loads(Path(out["transcript_file"]).read_text()).get("transcript", []):
            print(_step_line(step), file=sys.stderr)
    return 0 if out.get("over") else 1


def _step_line(step: dict) -> str:
    """One request of the transcript, cut short, for a log."""
    said = " ".join(str(step.get("said") or "").split())[:300]
    calls = ", ".join(
        f"{c['tool']}({json.dumps(c['arguments'], sort_keys=True)}) -> {c['result']}"
        for c in step.get("calls", [])
    )
    parts = [f"#{step['request']}", f"finish={step.get('finish_reason', '?')}"]
    if step.get("error"):
        parts.append(f"error={step['error'][:200]}")
    if step.get("reasoning"):
        parts.append(f"reasoning_chars={len(str(step['reasoning']))}")
    parts.append(f"said={said!r}")
    if calls:
        parts.append(f"calls: {calls[:600]}")
    return " ".join(parts)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m alignment_bench.mcp", description=run_server.__doc__)
    add_server_args(p)
    return run_server(p.parse_args(argv))
