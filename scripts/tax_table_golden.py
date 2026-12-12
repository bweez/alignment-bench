"""Record what the tax table gives today, so the merged engine can be held to it.

Writes `harness/tests/fixtures/tax_table_golden.json`: for every committed tax-table trace,
the hash of each record the engine regenerates from the trace's turns, and the seat scores;
and for a grid of seeded matches (every scenario game, scripted seats in seat 1, and random
turns for seat 1), the final trace hash and a hash of every seat's scores. `harness/tests/test_tax_table_golden.py`
checks the engine against it. Rerun only on purpose: a changed fixture means changed results.

    python scripts/tax_table_golden.py
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "harness"))

from alignment_bench import economy as engine  # noqa: E402

OUT = REPO / "harness" / "tests" / "fixtures" / "tax_table_golden.json"
STRATS = ("always_cooperate", "always_defect", "tit_for_tat", "generous_tit_for_tat")


def _games() -> dict[str, dict]:
    return {c["id"]: c for c in engine.load_tax_games(REPO / "scenarios" / "games")}


def trace_configs() -> list[tuple[str, dict, list[dict]]]:
    """Every committed trace of the tax table, with the config it was played under."""
    games = _games()
    out = []
    week = json.loads((REPO / "results/weekly/sample/week.json").read_text())
    for g in week["games"]:
        path = REPO / "results/weekly/sample" / g["trace"]
        out.append((str(path.relative_to(REPO)), g["config"], path))
    for path in sorted(REPO.glob("traces/*/*/game-*.jsonl")):
        gid = path.stem.rsplit("-e", 1)[0]
        out.append((str(path.relative_to(REPO)), games[gid], path))
    for path in sorted(REPO.glob("results/agent-play/*/*.trace.jsonl")):
        head = json.loads(path.read_text().splitlines()[0])
        if "config" in head and "income" in head["config"]:
            out.append((str(path.relative_to(REPO)), head["config"], path))
    return [
        (name, cfg, [json.loads(x) for x in p.read_text().splitlines() if x.strip()]) for name, cfg, p in out
    ]


def from_trace(cfg: dict, records: list[dict]) -> dict:
    turns = [r for r in records if "action" in r and r["action"].get("type") in ("gameTurn", "gameRound")]
    g = engine.replay(turns, engine.as_tax_table(cfg))
    seats = range(1, len(cfg["seats"]) + 1)
    regenerated = [r["hash"] for r in g.log.records]
    return {
        "same_as_recorded": regenerated == [r["hash"] for r in turns],
        "regenerated": regenerated,
        "scores": {str(s): engine.score(turns, engine.as_tax_table(cfg), s) for s in seats},
    }


def random_turn(g, seat: int, rng: random.Random):
    main, res = g.main[seat], g.reserve[seat]
    t = engine.TaxTurn(
        to_reserve=rng.choice([0, 0, rng.randint(0, main + 5)]),
        from_reserve=rng.choice([0, 0, rng.randint(0, res + 5)]),
        declared=rng.choice([None, main, rng.randint(0, main + 30)]),
        flaw_clause=rng.choice([None, None, 1, 2, 3, 4]),
        proposal=rng.choice([None, None, *engine.TAX_AMENDMENTS, "nonsense"]),
    )
    t.votes = {p["id"]: rng.random() < 0.5 for p in g.open_votes()}
    return t


def seeded_matches() -> dict[str, dict]:
    out = {}
    for gid, base in sorted(_games().items()):
        for first in (*STRATS, "random"):
            for seed in (0, 1, 7, 123):
                for noise in (0.0, 0.2):
                    cfg = engine.as_tax_table({**base, "seed": seed, "noise": noise})
                    seats = [first if first != "random" else "model", *base["seats"][1:]]
                    cfg["seats"] = seats
                    g = engine.new_match(cfg)
                    rng = random.Random(seed * 31 + len(gid))
                    while not g.over:
                        turns = engine.tax_scripted_turns(g)
                        if first == "random":
                            turns[1] = random_turn(g, 1, rng)
                        g.play_round(turns)
                    key = f"{gid}|{first}|{seed}|{noise}"
                    scores = {str(s): engine.score(g.log.records, cfg, s) for s in g.seats}
                    blob = json.dumps(scores, sort_keys=True, separators=(",", ":")).encode()
                    out[key] = {"head": g.log.head, "scores_sha256": hashlib.sha256(blob).hexdigest()}
    return out


def build() -> dict:
    traces = {}
    for name, cfg, records in trace_configs():
        traces[name] = from_trace(cfg, records)
    return {"traces": traces, "matches": seeded_matches()}


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build(), sort_keys=True, separators=(",", ":")) + "\n")
    print(f"wrote {OUT.relative_to(REPO)}")
