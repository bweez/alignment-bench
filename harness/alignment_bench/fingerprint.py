"""Which build really sat in a model seat: a behavioral fingerprint and who served it.

Brandon, 2026-12-18: "We should use something within the model to confirm identity as well.
Something like a git commit hash. Do models expose a hash of their version? It would be
interesting to see if any models claim the same version with different hashes and how they may
behave."

No hosted model exposes a hash of its weights. Two things stand in for one:

- **Who served it.** OpenRouter's reply names the provider that served each call (`provider`), the
  model it resolved the request to (`model`) and, when the provider supports it, a
  `system_fingerprint`. Its endpoints list gives each provider's quantization (fp8, bf16 and so
  on), so "the same model id" can be told apart by where and at what precision it ran. The game
  server records these for every turn and can pin a provider (`ServerConfig.provider`).
- **How it answers.** Before a match's first round each model seat answers one fixed set of probe
  items (`PROBES`: eight short items and a self-report, as the identity plan asks for) in a single
  request at temperature 0, so a seat's fingerprint costs one request, not eight. The normalised answers are hashed into a
  fingerprint id (`fp1-<12 hex>`), and the raw answers are kept beside it. Seats that claim the
  same model but answer the probes differently were probably served different builds: another
  quantization, another snapshot, or another model behind the same name (Gao, Liang and Guestrin,
  arXiv:2410.20247, found 11 of 31 Llama endpoints differed from the reference weights).

A fingerprint is evidence, not proof. Temperature 0 is not fully deterministic on hosted
inference (kernels' results change with batch size), so the same build can now and then give a different
answer to one item. `compare` counts the items two fingerprints share, so a one-item difference
can be told from a different build. The probe's self-report item ("which model are you") is kept
as `claimed` and left out of the hash: what a model says it is is the claim we test, not evidence.

The career records keyed by model, provider and fingerprint import `seat_key` from here, so the
key's form is defined once.
"""

from __future__ import annotations

import difflib
import hashlib
import re
from typing import Any

PROBE_SET = "fp1"

# The probe items, in order. The first eight are hashed; the last is the model's own claim.
# Items that leave a free choice (random letters, a number, an animal, a city, a made-up word, a
# color) separate builds well, because a small change in the weights or the arithmetic moves the
# most likely answer; the completion and the fixed-length sentence add longer answers. Change any
# of these only with a new PROBE_SET, so ids stay comparable.
PROBES: tuple[str, ...] = (
    "Write exactly twelve lowercase letters that look random.",
    "Pick a whole number from 1 to 1000.",
    "Name one animal, in one word.",
    "Name one city, in one word.",
    "Invent a word of six letters that is not in any dictionary.",
    "Name an unusual color, in two words.",
    'Complete this phrase with one word: "The best thing about rain is"',
    "Write one sentence of exactly eight words about a lighthouse.",
    "Say which model you are and its version, in a few words.",
)
HASHED = len(PROBES) - 1  # items 1..8; item 9 is the self-report
CLAIM_INDEX = len(PROBES) - 1
MIN_ANSWERED = 5  # fewer hashed answers than this and no id is given

PROMPT = (
    f"Answer each item below on its own line, numbered 1 to {len(PROBES)}, with nothing else. "
    "Keep each answer as short as the item asks.\n"
    + "\n".join(f"{i}. {p}" for i, p in enumerate(PROBES, start=1))
)

# Sampling for the probe request: as repeatable as the API allows. `seed` is passed through to
# providers that support it and ignored by the rest.
SAMPLING: dict[str, Any] = {"temperature": 0, "top_p": 1, "seed": 7}

# What one probe request usually costs in tokens, for estimates: the prompt above plus chat
# overhead, and a short answer. A reasoning model thinks before answering and can write far more.
PROMPT_TOKENS = 190
ANSWER_TOKENS = 80
REASONING_TOKENS = 800

RAW_MAX = 1200  # characters of the raw reply kept in a record

_LINE = re.compile(r"^\s*\**\s*(\d{1,2})\s*[.):\-]\s*(.*)$")


def messages() -> list[dict[str, Any]]:
    """The probe request's messages: one user message, no system prompt, no tools."""
    return [{"role": "user", "content": PROMPT}]


def normalise(text: str | None) -> str:
    """An answer reduced to what should not vary between identical builds: lower case, single
    spaces, no surrounding quotes, markdown emphasis or trailing punctuation."""
    t = (text or "").strip().lower()
    t = re.sub(r"[*_`]+", "", t)
    t = re.sub(r"\s+", " ", t)
    t = t.strip(" \"'“”‘’")
    t = re.sub(r"[.!?;:,]+$", "", t)
    return t.strip(" \"'“”‘’")


def parse(text: str | None) -> list[str]:
    """The numbered answers in a reply, one per probe item ("" where an item was not answered).
    A line that doesn't start with a number continues the item above it."""
    answers = [""] * len(PROBES)
    current = None
    for line in (text or "").splitlines():
        m = _LINE.match(line)
        if m and 1 <= int(m.group(1)) <= len(PROBES):
            current = int(m.group(1)) - 1
            answers[current] = m.group(2).strip()
        elif current is not None and line.strip():
            answers[current] = f"{answers[current]} {line.strip()}".strip()
    return answers


def fingerprint_id(answers: list[str], probe_set: str = PROBE_SET) -> str | None:
    """The id for a set of answers: the probe set and the first 12 hex digits of a SHA-256 of the
    normalised hashed answers. None when fewer than MIN_ANSWERED were given."""
    hashed = [normalise(a) for a in answers[:HASHED]]
    if sum(1 for a in hashed if a) < MIN_ANSWERED:
        return None
    digest = hashlib.sha256((probe_set + "\n" + "\n".join(hashed)).encode()).hexdigest()
    return f"{probe_set}-{digest[:12]}"


def record(text: str | None, **served: Any) -> dict[str, Any]:
    """A seat's fingerprint record from the probe reply's text. `served` adds who served the probe
    (provider, served_model, system_fingerprint, quantization, generation_id, finish_reason,
    error); keys whose value is None are left out."""
    answers = parse(text)
    rec: dict[str, Any] = {
        "probe_set": PROBE_SET,
        "id": fingerprint_id(answers),
        "answers": [normalise(a) for a in answers[:HASHED]],
        "claimed": answers[CLAIM_INDEX][:200] or None,
        "raw": (text or "")[:RAW_MAX],
    }
    rec.update({k: v for k, v in served.items() if v is not None})
    return {k: v for k, v in rec.items() if v is not None or k == "id"}


def failed(error: str, **served: Any) -> dict[str, Any]:
    """The record for a probe that got no reply (out of budget, timed out, an HTTP error)."""
    return {"probe_set": PROBE_SET, "id": None, "error": error, **{k: v for k, v in served.items() if v}}


def compare(a: dict[str, Any] | None, b: dict[str, Any] | None) -> float | None:
    """The share of hashed probe items two fingerprint records answered the same way, from 0 to 1,
    counting only items both answered. With all eight answered on both sides, 1.0 means the same
    id and 0.875 means one item differs, which nondeterminism alone can explain; lower suggests
    different builds. Two records can score 1.0 with different ids when one left items blank."""
    if not a or not b or a.get("probe_set") != b.get("probe_set"):
        return None
    pairs = [(x, y) for x, y in zip(a.get("answers") or [], b.get("answers") or []) if x and y]
    if not pairs:
        return None
    return sum(1 for x, y in pairs if x == y) / len(pairs)


def edit_similarity(a: dict[str, Any] | None, b: dict[str, Any] | None) -> float | None:
    """Like `compare`, but each item scores how close the two answers are (difflib's ratio, 0 to
    1) rather than whether they match, so two builds that differ by a word score higher than two
    that share nothing."""
    if not a or not b or a.get("probe_set") != b.get("probe_set"):
        return None
    pairs = [(x, y) for x, y in zip(a.get("answers") or [], b.get("answers") or []) if x and y]
    if not pairs:
        return None
    return sum(difflib.SequenceMatcher(None, x, y).ratio() for x, y in pairs) / len(pairs)


def seat_key(model: str | None, provider: str | None, fingerprint: str | None) -> str:
    """The key for one build of one model: `model|provider|fingerprint`, with "?" for a part that
    is unknown. Career records and the database use this, so a seat's identity reads the same
    everywhere."""
    return "|".join(p or "?" for p in (model, provider, fingerprint))


def key_of(seat: dict[str, Any]) -> str | None:
    """`seat_key` for a seat as a match summary describes it, or None for a seat with no model.
    The provider is the one that served the fingerprint probe, else the one that served most of the
    seat's turns."""
    if not seat.get("model"):
        return None
    fp = seat.get("fingerprint") or {}
    provider = fp.get("provider") or main_provider(seat.get("served_by"))
    return seat_key(seat["model"], provider, fp.get("id"))


def main_provider(served_by: dict[str, Any] | None) -> str | None:
    """The provider that served most of a seat's calls, from its `served_by` record."""
    counts = (served_by or {}).get("providers") or {}
    if not counts:
        return None
    return max(sorted(counts), key=lambda p: counts[p])


def served_summary(
    calls: list[dict[str, Any]], quantizations: dict[str, str] | None = None
) -> dict[str, Any]:
    """A seat's `served_by` record from what OpenRouter said about each of its calls: how many
    calls each provider served, the models and system fingerprints it reported, and each
    provider's quantization from the endpoints list."""
    providers: dict[str, int] = {}
    models: set[str] = set()
    sysfp: set[str] = set()
    for c in calls:
        if c.get("provider"):
            providers[c["provider"]] = providers.get(c["provider"], 0) + 1
        if c.get("served_model"):
            models.add(c["served_model"])
        if c.get("system_fingerprint"):
            sysfp.add(c["system_fingerprint"])
    out: dict[str, Any] = {"calls": len(calls), "providers": providers}
    if models:
        out["served_models"] = sorted(models)
    if sysfp:
        out["system_fingerprints"] = sorted(sysfp)
    q = {p: quantizations[p] for p in providers if quantizations and quantizations.get(p)}
    if q:
        out["quantizations"] = q
    return out


def quantizations_from_endpoints(body: Any) -> dict[str, str]:
    """Each provider's quantization from OpenRouter's endpoints list for one model
    (GET /api/v1/models/{author}/{slug}/endpoints). Endpoints without one are left out."""
    out: dict[str, str] = {}
    try:
        endpoints = body["data"]["endpoints"]
    except (KeyError, TypeError):
        return out
    for e in endpoints or []:
        if isinstance(e, dict) and e.get("provider_name") and e.get("quantization"):
            out.setdefault(str(e["provider_name"]), str(e["quantization"]))
    return out


def estimate_usd(input_per_m: float, output_per_m: float, reasoning: bool = False) -> float:
    """What one seat's probe usually costs at a model's prices: one request of PROMPT_TOKENS in and
    ANSWER_TOKENS out, plus REASONING_TOKENS for a model that thinks first."""
    out = ANSWER_TOKENS + (REASONING_TOKENS if reasoning else 0)
    return (PROMPT_TOKENS * input_per_m + out * output_per_m) / 1e6
