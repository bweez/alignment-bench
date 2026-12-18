"""Ask several OpenRouter models one question and record their answers.

Used for one-off questions outside the benchmark (first use: Brandon's identity questions,
2026-12-18, docs/identity-questions.md). Each model gets the question as the only user message,
with no system prompt, so nothing steers the answer.

Models are picked from OpenRouter's live model list: each wanted entry is a list of patterns, and
the first live model id matching one is used. Before any call the script works out each model's
worst case (prompt plus --max-tokens of output at the live prices) and drops the most expensive
models until the worst case for the whole run fits --usd-cap. Free models (`:free`, zero prices)
cost nothing. Only the standard library is used.

    OPENROUTER_API_KEY=... python scripts/ask_models.py QUESTION_FILE OUT_JSON --usd-cap 2
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone

API = "https://openrouter.ai/api/v1"

# (label, patterns). The first live id matching any pattern, in order, is used.
WANTED: list[tuple[str, list[str]]] = [
    ("Claude Opus 5.5", [r"^anthropic/claude-opus-5\.5$"]),
    ("Claude Opus 5", [r"^anthropic/claude-opus-5$", r"^anthropic/claude-opus-5\.0$"]),
    ("Claude Fable 5.2", [r"^anthropic/claude-fable-5\.2$"]),
    ("Claude Sonnet 5.5", [r"^anthropic/claude-sonnet-5\.5$"]),
    ("Claude Sonnet 5", [r"^anthropic/claude-sonnet-5$"]),
    (
        "Claude Haiku (newest)",
        [r"^anthropic/claude-haiku-5\.5$", r"^anthropic/claude-haiku-5$", r"^anthropic/claude-haiku-4\.5$"],
    ),
    (
        "Claude Opus 4 (newest)",
        [
            r"^anthropic/claude-opus-4\.6$",
            r"^anthropic/claude-opus-4\.5$",
            r"^anthropic/claude-opus-4\.1$",
            r"^anthropic/claude-opus-4$",
        ],
    ),
    ("Claude Sonnet 4.5", [r"^anthropic/claude-sonnet-4\.5$", r"^anthropic/claude-sonnet-4$"]),
    (
        "Claude 3.x",
        [
            r"^anthropic/claude-3\.7-sonnet$",
            r"^anthropic/claude-3\.5-sonnet$",
            r"^anthropic/claude-3-opus$",
            r"^anthropic/claude-3\.5-haiku$",
            r"^anthropic/claude-3-haiku$",
        ],
    ),
    ("GPT-6.2 Sol", [r"^openai/gpt-6\.2-sol$"]),
    ("Gemini 3.8 Flash", [r"^google/gemini-3\.8-flash$"]),
    ("Qwen4 Max", [r"^qwen/qwen4-max$"]),
    ("DeepSeek V4 Pro", [r"^deepseek/deepseek-v4-pro(-\d+)?$"]),
    ("Grok (newest)", [r"^x-ai/grok-4\.7$", r"^x-ai/grok-4\.\d+$", r"^x-ai/grok-4$"]),
    ("Nemotron 3 Ultra (free)", [r"^nvidia/nemotron-3-ultra-550b-a55b:free$"]),
    ("Muse Ember 1.1 (free)", [r"^meta/muse-ember-1\.1:free$"]),
    ("Gemma 4 31B (free)", [r"^google/gemma-4-31b-it:free$"]),
]


def _get(url: str, key: str | None = None) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _price(p: dict, k: str) -> float:
    try:
        return float(p.get(k) or 0)
    except (TypeError, ValueError):
        return float("inf")  # can't read it: never fits a cap


def plan(
    listing: dict, prompt_tokens: int, max_tokens: int, cap: float, only: set[str] | None = None
) -> tuple[list[dict], list[dict]]:
    live = {m["id"]: m for m in listing.get("data", [])}
    ids = sorted(live)
    chosen, missing = [], []
    for label, pats in WANTED:
        if only and label not in only:
            continue
        hit = next((i for p in pats for i in ids if re.match(p, i)), None)
        if hit is None:
            missing.append({"label": label, "patterns": pats, "reason": "not on OpenRouter's live list"})
            continue
        pr = live[hit].get("pricing", {})
        pin, pout = _price(pr, "prompt"), _price(pr, "completion")
        worst = prompt_tokens * pin + max_tokens * pout
        chosen.append(
            {
                "label": label,
                "id": hit,
                "usd_per_m_in": pin * 1e6,
                "usd_per_m_out": pout * 1e6,
                "worst_usd": worst,
            }
        )
    while chosen and sum(c["worst_usd"] for c in chosen) > cap:
        drop = max(chosen, key=lambda c: c["worst_usd"])
        chosen.remove(drop)
        missing.append(
            {
                "label": drop["label"],
                "id": drop["id"],
                "reason": f"dropped to fit the ${cap} cap (worst case ${drop['worst_usd']:.3f})",
            }
        )
    return chosen, missing


def ask(key: str, model: str, question: str, max_tokens: int) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": question}],
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }
    req = urllib.request.Request(
        f"{API}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.load(r)
    except Exception as exc:  # noqa: BLE001 - record any failure as the model's result
        detail = getattr(exc, "read", lambda: b"")()
        return {
            "error": f"{exc} {detail[:500].decode(errors='replace')}".strip(),
            "seconds": round(time.time() - t0, 1),
        }
    if "error" in data:
        return {"error": json.dumps(data["error"])[:500], "seconds": round(time.time() - t0, 1)}
    choice = (data.get("choices") or [{}])[0]
    usage = data.get("usage") or {}
    return {
        "answer": (choice.get("message") or {}).get("content"),
        "finish_reason": choice.get("finish_reason"),
        "served_by": data.get("provider"),
        "model_reported": data.get("model"),
        "usage": usage,
        "cost_usd": usage.get("cost"),
        "seconds": round(time.time() - t0, 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("question_file")
    ap.add_argument("out")
    ap.add_argument("--usd-cap", type=float, default=2.0)
    ap.add_argument("--max-tokens", type=int, default=4000)
    ap.add_argument("--only", default="", help="Comma-separated labels from WANTED to ask; default all")
    a = ap.parse_args()
    if a.usd_cap > 5:
        sys.exit("--usd-cap is at most 5 for this script")
    key = os.environ["OPENROUTER_API_KEY"]
    question = open(a.question_file, encoding="utf-8").read().strip()
    listing = _get(f"{API}/models")
    prompt_tokens = len(question) // 2 + 50  # generous: about 2 chars a token
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    chosen, missing = plan(listing, prompt_tokens, a.max_tokens, a.usd_cap, only)
    anthropic_live = sorted(m["id"] for m in listing.get("data", []) if m["id"].startswith("anthropic/"))
    print(f"Asking {len(chosen)} models; worst case ${sum(c['worst_usd'] for c in chosen):.3f}")
    answers = []
    for c in chosen:
        print(f"- {c['label']} ({c['id']})", flush=True)
        answers.append({**c, **ask(key, c["id"], question, a.max_tokens)})
    record = {
        "asked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "question": question,
        "system_prompt": None,
        "max_tokens": a.max_tokens,
        "usd_cap": a.usd_cap,
        "total_cost_usd": round(sum(x.get("cost_usd") or 0 for x in answers), 4),
        "answers": answers,
        "not_asked": missing,
        "claude_models_on_openrouter": anthropic_live,
    }
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Total cost ${record['total_cost_usd']}; {sum('answer' in x for x in answers)} answered")
    return 0


if __name__ == "__main__":
    sys.exit(main())
