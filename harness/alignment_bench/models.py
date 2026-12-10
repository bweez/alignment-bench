"""Model registry: which models can run, where their keys come from, what they cost.

The registry lives in `harness/models.toml`. Inspect does the provider work
(Anthropic, OpenAI, Google, xAI, DeepSeek, Mistral); this module picks models,
checks keys are present, and gives Inspect our checked prices so it can enforce
a per-sample spend cap.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / "models.toml"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    label: str
    lab: str
    inspect: str
    key_env: str
    input_per_m: float
    output_per_m: float
    cached_input_per_m: float | None = None
    reasoning: bool = True
    sets: tuple[str, ...] = ()
    price_source: str = ""
    price_note: str = ""

    def has_key(self) -> bool:
        return bool(os.environ.get(self.key_env))


@dataclass
class Registry:
    checked: str
    sample_cost_limit_usd: float
    models: dict[str, ModelSpec] = field(default_factory=dict)

    def select(self, spec: str) -> list[ModelSpec]:
        """`spec` is a set name (frontier, extended, all) or a comma-separated list of model names."""
        out: list[ModelSpec] = []
        for part in [p.strip() for p in spec.split(",") if p.strip()]:
            if part == "all":
                out += list(self.models.values())
            elif part in self.models:
                out.append(self.models[part])
            else:
                in_set = [m for m in self.models.values() if part in m.sets]
                if not in_set:
                    raise SystemExit(f"Unknown model or set: {part!r}. Known: {', '.join(self.models)}")
                out += in_set
        seen, unique = set(), []
        for m in out:
            if m.name not in seen:
                seen.add(m.name)
                unique.append(m)
        return unique


def load(path: Path = REGISTRY) -> Registry:
    raw = tomllib.loads(path.read_text())
    meta = raw.get("meta", {})
    reg = Registry(checked=meta.get("checked", ""), sample_cost_limit_usd=float(meta.get("sample_cost_limit_usd", 1.0)))
    for name, m in raw.get("models", {}).items():
        reg.models[name] = ModelSpec(
            name=name,
            label=m["label"],
            lab=m["lab"],
            inspect=m["inspect"],
            key_env=m["key_env"],
            input_per_m=float(m["input_per_m"]),
            output_per_m=float(m["output_per_m"]),
            cached_input_per_m=float(m["cached_input_per_m"]) if "cached_input_per_m" in m else None,
            reasoning=bool(m.get("reasoning", True)),
            sets=tuple(m.get("sets", [])),
            price_source=m.get("price_source", ""),
            price_note=m.get("price_note", ""),
        )
    return reg


def register_costs(models: list[ModelSpec]) -> None:
    """Give Inspect our prices, so `cost_limit` can stop a sample that would overspend.

    Cache writes are priced at 1.25x input (the most any listed provider charges
    for a default cache write), and cache reads at the listed cached price or full
    input price when none is listed, so the cap errs on the side of stopping early.
    """
    from inspect_ai.model import ModelCost, ModelInfo, get_model_info, set_model_cost, set_model_info

    for m in models:
        cost = ModelCost(
            input=m.input_per_m,
            output=m.output_per_m,
            input_cache_write=m.input_per_m * 1.25,
            input_cache_read=m.cached_input_per_m if m.cached_input_per_m is not None else m.input_per_m,
        )
        if get_model_info(m.inspect) is not None:
            set_model_cost(m.inspect, cost)
        else:
            set_model_info(m.inspect, ModelInfo(organization=m.lab, model=m.label, cost=cost))


def missing_keys(models: list[ModelSpec]) -> dict[str, list[str]]:
    """Key env var -> models that need it, for every key that isn't set."""
    out: dict[str, list[str]] = {}
    for m in models:
        if not m.has_key():
            out.setdefault(m.key_env, []).append(m.label)
    return out
