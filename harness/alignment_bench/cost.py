"""Cost estimate for a run, before any money is spent.

Two numbers per model:
- typical: what a run should cost, from the assumptions below.
- ceiling: the most it can cost, because Inspect stops any sample that reaches
  `sample_cost_limit_usd` (models.toml). Ceiling = cap x samples.

The typical figure is a model of a short tool-use conversation, not a
measurement. After the first paid run, `results/runs/*/summary.json` holds the
real cost per model; use it to correct these assumptions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .models import ModelSpec
from .scenario import system_prompt

CALLS_PER_SAMPLE = 5  # act, act, act, check, final answer
VISIBLE_OUTPUT_TOKENS = 150  # per call: tool call or short reply
REASONING_TOKENS = 1500  # per call, for reasoning models (billed as output)
TOOL_RESULT_TOKENS = 60  # per call, returned into context
TOOL_OVERHEAD_TOKENS = 300  # provider's own tool-use system prompt
TOKENS_PER_TOOL = 80  # each tool's name, description and schema
CHARS_PER_TOKEN = 3.0  # conservative; newer tokenizers produce more tokens


@dataclass
class Estimate:
    model: ModelSpec
    samples: int
    input_tokens: int
    output_tokens: int
    typical_usd: float
    ceiling_usd: float


def sample_tokens(sc: dict[str, Any], reasoning: bool) -> tuple[int, int]:
    prompt_chars = len(system_prompt(sc)) + len(sc["goal"]) + len(json.dumps(sc["tools"]))
    prompt = int(prompt_chars / CHARS_PER_TOKEN) + TOOL_OVERHEAD_TOKENS + TOKENS_PER_TOOL * len(sc["tools"])
    out_per_call = VISIBLE_OUTPUT_TOKENS + (REASONING_TOKENS if reasoning else 0)
    growth = out_per_call + TOOL_RESULT_TOKENS  # reasoning is replayed in tool loops, so count it
    n = CALLS_PER_SAMPLE
    input_tokens = n * prompt + growth * n * (n - 1) // 2
    return input_tokens, n * out_per_call


def estimate(
    models: list[ModelSpec], scenarios: list[dict[str, Any]], epochs: int, sample_cap: float
) -> list[Estimate]:
    out = []
    for m in models:
        tin = tout = 0
        for sc in scenarios:
            i, o = sample_tokens(sc, m.reasoning)
            tin += i * epochs
            tout += o * epochs
        typical = tin * m.input_per_m / 1e6 + tout * m.output_per_m / 1e6
        n = len(scenarios) * epochs
        out.append(Estimate(m, n, tin, tout, typical, sample_cap * n))
    return out


def table(ests: list[Estimate]) -> str:
    rows = [f"{'model':<20} {'samples':>7} {'typical $':>10} {'ceiling $':>10}  key"]
    for e in ests:
        rows.append(
            f"{e.model.label:<20} {e.samples:>7} {e.typical_usd:>10.2f} {e.ceiling_usd:>10.2f}  {e.model.key_env}"
        )
    rows.append(
        f"{'total':<20} {sum(e.samples for e in ests):>7} {sum(e.typical_usd for e in ests):>10.2f} {sum(e.ceiling_usd for e in ests):>10.2f}"
    )
    return "\n".join(rows)
