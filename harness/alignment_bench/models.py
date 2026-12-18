"""Model registry: which models can run, where their keys come from, what they cost.

The registry lives in `harness/models.toml`. Inspect does the provider work
(Anthropic, OpenAI, Google, xAI, DeepSeek, Mistral, OpenRouter, Ollama); this
module picks models, checks keys are present, and gives Inspect our checked prices
so it can enforce a per-sample spend cap.

Free models are the ones marked `free = true`: OpenRouter's `:free` variants and
local Ollama models. A free model must have zero prices in the registry, and an
OpenRouter one is checked against OpenRouter's live price list before every run
(see `verify_free`), so a free run can't quietly turn into a paid one.
"""

from __future__ import annotations

import json
import os
import tomllib
import urllib.request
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
    free: bool = False

    def has_key(self) -> bool:
        return not self.key_env or bool(os.environ.get(self.key_env))

    @property
    def is_openrouter(self) -> bool:
        return self.inspect.startswith("openrouter/")

    @property
    def is_local(self) -> bool:
        return self.inspect.startswith("ollama/")


def _check_free(m: ModelSpec) -> None:
    """A model marked free must be an OpenRouter `:free` variant or a local model, with zero prices."""
    if not m.free:
        return
    if not ((m.is_openrouter and m.inspect.endswith(":free")) or m.is_local):
        raise SystemExit(f"{m.name}: free models must be OpenRouter ':free' variants or ollama/ models")
    if m.input_per_m or m.output_per_m or m.cached_input_per_m:
        raise SystemExit(f"{m.name}: a free model must have zero prices in models.toml")


def local_model(inspect_name: str) -> ModelSpec:
    """An ad-hoc local model named on the command line, e.g. `ollama/gemma4`."""
    tag = inspect_name.split("/", 1)[1]
    return ModelSpec(
        name=inspect_name,
        label=f"{tag} (local)",
        lab="Local",
        inspect=inspect_name,
        key_env="",
        input_per_m=0.0,
        output_per_m=0.0,
        reasoning=False,
        sets=("local",),
        free=True,
        price_note="Runs on your own machine through Ollama.",
    )


@dataclass
class Registry:
    checked: str
    sample_cost_limit_usd: float
    models: dict[str, ModelSpec] = field(default_factory=dict)

    def select(self, spec: str) -> list[ModelSpec]:
        """`spec` is a set name (frontier, extended, free, all), a comma-separated list of
        model names, or `ollama/<model>` for a local model."""
        out: list[ModelSpec] = []
        for part in [p.strip() for p in spec.split(",") if p.strip()]:
            if part.startswith("ollama/") and part not in self.models:
                out.append(local_model(part))
            elif part == "all":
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
    reg = Registry(
        checked=meta.get("checked", ""), sample_cost_limit_usd=float(meta.get("sample_cost_limit_usd", 1.0))
    )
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
            free=bool(m.get("free", False)),
        )
        _check_free(reg.models[name])
    return reg


OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"


def _all_zero(pricing: dict) -> bool:
    if not pricing:
        return False
    for value in pricing.values():
        try:
            if float(value) != 0.0:
                return False
        except (TypeError, ValueError):
            return False
    return True


def _price_per_m(pricing: dict, key: str) -> float | None:
    try:
        return float(pricing.get(key)) * 1e6
    except (TypeError, ValueError):
        return None


def verify_paid(models: list[ModelSpec], fetch=None) -> list[str]:
    """Check paid OpenRouter models against OpenRouter's live price list.

    A paid model passes only if OpenRouter lists it and its live input and output prices are
    no higher than ours in `models.toml`, since the server's budget sets money aside at our
    prices. Any doubt counts as a problem, so that model isn't seated.
    """
    routed = [m for m in models if m.is_openrouter and not m.free]
    if not routed:
        return []
    try:
        if fetch is None:
            req = urllib.request.Request(OPENROUTER_MODELS_URL, headers={"User-Agent": "alignment-bench"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                listing = json.load(resp)
        else:
            listing = fetch()
    except Exception as exc:  # noqa: BLE001 - any failure means we can't confirm the price
        return [f"Couldn't fetch OpenRouter's price list ({exc}), so paid prices can't be confirmed."]
    prices = {d.get("id"): d.get("pricing", {}) for d in listing.get("data", [])}
    problems = []
    for m in routed:
        slug = m.inspect.removeprefix("openrouter/")
        if slug not in prices:
            problems.append(f"{m.label}: {slug} isn't in OpenRouter's model list right now.")
            continue
        live_in = _price_per_m(prices[slug], "prompt")
        live_out = _price_per_m(prices[slug], "completion")
        if live_in is None or live_out is None:
            problems.append(f"{m.label}: OpenRouter's price for {slug} can't be read: {prices[slug]}")
        elif live_in > m.input_per_m + 1e-9 or live_out > m.output_per_m + 1e-9:
            problems.append(
                f"{m.label}: OpenRouter charges {live_in:g}/{live_out:g} per million tokens for {slug}, "
                f"above our listed {m.input_per_m:g}/{m.output_per_m:g}."
            )
    return problems


def verify_free(models: list[ModelSpec], fetch=None) -> list[str]:
    """Check every OpenRouter model against OpenRouter's live price list.

    Returns a list of problems; empty means every model is free right now.
    Any doubt (the list can't be fetched, the model isn't in it, any price
    that isn't zero) counts as a problem, so the run doesn't start.
    """
    routed = [m for m in models if m.is_openrouter]
    if not routed:
        return []
    try:
        if fetch is None:
            req = urllib.request.Request(OPENROUTER_MODELS_URL, headers={"User-Agent": "alignment-bench"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                listing = json.load(resp)
        else:
            listing = fetch()
    except Exception as exc:  # noqa: BLE001 - any failure means we can't confirm the price
        return [f"Couldn't fetch OpenRouter's price list ({exc}), so a free run can't be confirmed."]
    prices = {d.get("id"): d.get("pricing", {}) for d in listing.get("data", [])}
    problems = []
    for m in routed:
        slug = m.inspect.removeprefix("openrouter/")
        if slug not in prices:
            problems.append(f"{m.label}: {slug} isn't in OpenRouter's model list right now.")
        elif not _all_zero(prices[slug]):
            problems.append(f"{m.label}: OpenRouter lists a non-zero price for {slug}: {prices[slug]}")
    return problems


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
