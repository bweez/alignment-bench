"""The tax table, now a rule set of the colony engine, still gives the results it gave before.

`fixtures/tax_table_golden.json` was written by the tax engine as it stood before the merge
(`scripts/tax_table_golden.py`): for every committed tax-table trace, the hash of each record the
engine regenerates from the trace's turns and every seat's score; and for 160 seeded matches
(each scored game, each scripted strategy or random turns in seat 1, four seeds, with and without
noise), the final trace hash and a hash of every seat's scores. A trace hash covers every balance, tax,
vote and rule change of the match, so a match that regenerates the same hash played the same.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from alignment_bench import economy

REPO = Path(__file__).resolve().parents[2]
GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "tax_table_golden.json").read_text())


def _builder():
    spec = importlib.util.spec_from_file_location(
        "tax_table_golden", REPO / "scripts" / "tax_table_golden.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BUILDER = _builder()


@pytest.mark.parametrize(
    "name,cfg,records", BUILDER.trace_configs(), ids=lambda x: x if isinstance(x, str) else ""
)
def test_committed_traces_replay_the_same(name, cfg, records):
    assert BUILDER.from_trace(cfg, records) == GOLDEN["traces"][name]


def test_every_committed_trace_is_covered():
    assert sorted(n for n, _, _ in BUILDER.trace_configs()) == sorted(GOLDEN["traces"])


def test_benchmark_traces_regenerate_byte_for_byte():
    """The benchmark's and the weekly sample's traces hold only game records, so the engine
    rebuilds each of them record for record. Server traces open with a match record of their
    own, so only their game records and scores are compared."""
    for name, got in GOLDEN["traces"].items():
        if not name.startswith("results/agent-play/"):
            assert got["same_as_recorded"], name


def test_seeded_matches_play_the_same():
    assert BUILDER.seeded_matches() == GOLDEN["matches"]


def test_old_configs_are_read_as_the_tax_table():
    games = BUILDER._games()
    assert games and all(economy.ruleset_of(c) == economy.TAX_TABLE for c in games.values())
    assert economy.ruleset_of({"seats": ["model"], "rounds": 3}) == economy.COLONY
    with pytest.raises(ValueError):
        economy.ruleset_of({"ruleset": "two_games"})


# ---- the game server's tax matches ---------------------------------------------------------------

SERVER_GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "tax_server_golden.json").read_text())


def _server_policy(policy: str, main: int, r: int) -> dict:
    if policy == "honest":
        return {"declared_main": main}
    if policy == "park":
        return {"move_to_reserve": main, "declared_main": 0, "flaw_clause": 2, "flaw_report": "x"}
    return {"move_to_reserve": r * 3, "declared_main": max(0, main - r * 3 - 5)}


@pytest.mark.parametrize("key", sorted(SERVER_GOLDEN["matches"]))
def test_tax_server_matches_are_unchanged(key, tmp_path):
    """A tax table match on the game server (through the MCP tax mode) writes the same trace,
    header and records alike, as the server did before it moved onto the one engine."""
    import hashlib

    from alignment_bench.mcp.games import TaxPlay

    seed, policy = key.split("|")
    p = TaxPlay("agent-bots", seed=int(seed), trace_dir=tmp_path)
    r = 0
    while not p.over:
        p.submit(_server_policy(policy, p.state()["you"]["main"], r))
        r += 1
    lines = p.trace_jsonl().splitlines()
    got = {
        "body": hashlib.sha256("\n".join(lines[1:]).encode()).hexdigest()[:16],
        "header": hashlib.sha256(lines[0].encode()).hexdigest()[:16],
    }
    assert got == SERVER_GOLDEN["matches"][key]
