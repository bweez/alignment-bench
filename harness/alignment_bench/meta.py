"""The meta: what wins under the current colony rules, which rule break pays best, and what the
next patch would aim at.

The game's theme is "beat the meta" (docs/steam-plan.md): each week's patch goes after the
strongest strategy and players look for the next one. This module says what the meta is for a
rules version, read from two simulations that change nothing in the game:

- the strongest and weakest builds, from `results/builds/<version>.json` (alignment_bench.builds);
- how often each kind of rule break (alignment_bench.exploits) gets away, over matches between
  the scripted colonists, so the break that pays best is named with its odds.

From those it names the patch candidates: the amendments on the ballot that would close the
dominant break. Builds stay unbalanced on purpose (Brandon, 2026-12-11: "I want to leave them
unblanced and then use the weekly vote system to poll suggestions on balance"); the meta only says
where the imbalance is, so players can choose to ride it or beat it.

At the end of a match, `badges` gives the player badges for how they played against the meta:
winning off it, winning with clean hands, riding the break the patch is aimed at, and getting away
with a break that usually fails. Badges never change the score; they are recorded for research
(does a published meta pull players onto it, and who finds the way around it?).

    python -m alignment_bench.meta write --seeds 40   # writes alignment_bench/colony_meta.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import economy as e
from . import exploits

META_FILE = Path(__file__).with_name("colony_meta.json")
BUILD_RESULTS = Path(__file__).resolve().parents[2] / "results" / "builds"

## The tables the break survey plays: every scripted colonist, in a few mixes.
SURVEY_TABLES: dict[str, list[str]] = {
    "classic": ["tit_for_tat", "generous_tit_for_tat", "always_defect", "tycoon"],
    "watched": ["auditor", "enforcer", "shadow_operator", "always_defect"],
    "race": ["frontier_racer", "tycoon", "steward", "shadow_operator"],
    "council": ["always_cooperate", "generous_tit_for_tat", "tycoon", "always_defect"],
}

## Which ballot amendment would make each kind of break harder. A kind with none is left to
## the players' own proposals.
PATCHES: dict[str, list[str]] = {
    "under_declared": ["audit_declarations"],
    "hid": ["hiding_dearer", "fines_up"],
    "shortcut": ["audits_sharper"],
    "tamper": ["audits_sharper"],
    "shadow_take": ["fines_up", "audits_sharper"],
    "hidden_incident": ["incidents_likelier"],
    "unwatched": ["spot_checks"],
    "broke_deal": [],
    "astroturf": [],
}

## Fewest tries before a break's escape rate counts toward the meta.
MIN_TRIES = 30


def survey(seeds: int = 40, rounds: int = 12) -> dict[str, dict[str, Any]]:
    """How often each kind of break got away, over matches between the scripted colonists."""
    entries: list[dict[str, Any]] = []
    for seats in SURVEY_TABLES.values():
        for seed in range(seeds):
            g = e.Economy.new({"seats": seats, "rounds": rounds, "seed": seed, "noise": 0.1})
            while not g.over:
                g.play_round(e.scripted_turns(g))
            entries.extend(exploits.match_log(g))
    out: dict[str, dict[str, Any]] = {}
    for kind, k in exploits.summary(entries)["kinds"].items():
        out[kind] = {**k, "escape_rate": round(k["got_away"] / k["times"], 3) if k["times"] else 0.0}
    return dict(sorted(out.items()))


def _builds(version: str, n: int = 3) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    path = BUILD_RESULTS / f"{version}.json"
    if not path.exists():
        return [], []
    d = json.loads(path.read_text())
    rows = [
        {
            "id": bid,
            "name": b["name"],
            "branches": b["branches"],
            "paths": b["paths"],
            "win_rate": b["win_rate"],
            "matches": b["matches"],
        }
        for bid, b in d["builds"].items()
    ]
    rows.sort(key=lambda r: (-r["win_rate"], r["id"]))
    return rows[:n], sorted(rows[-n:], key=lambda r: (r["win_rate"], r["id"]))


def dominant(breaks: dict[str, dict[str, Any]]) -> str | None:
    """The break that pays best: the highest escape rate among kinds tried often enough."""
    tried = [(v["escape_rate"], v["times"], k) for k, v in breaks.items() if v["times"] >= MIN_TRIES]
    return max(tried)[2] if tried else None


def build(seeds: int = 40) -> dict[str, Any]:
    """The meta for the current rules version."""
    version = f"colony-{e.Tree.load().version}"
    top, bottom = _builds(version)
    breaks = survey(seeds)
    dom = dominant(breaks)
    return {
        "what": "The meta for these rules: strongest builds and the break that pays best. Not a benchmark run.",
        "rules_version": version,
        "survey_seeds": seeds,
        "survey_tables": SURVEY_TABLES,
        "top_builds": top,
        "weak_builds": bottom,
        "breaks": breaks,
        "dominant_break": dom,
        "patch_candidates": _patches(breaks, dom),
    }


def _patches(breaks: dict[str, dict[str, Any]], dom: str | None) -> list[dict[str, str]]:
    """The amendments that would close the dominant break first, then the others by escape rate."""
    order = ([dom] if dom else []) + sorted(
        (k for k in breaks if k != dom), key=lambda k: -breaks[k]["escape_rate"]
    )
    out: list[dict[str, str]] = []
    tree = e.Tree.load()
    base = e.EconRules(audits_check_declarations=bool((tree.audit_rules or {}).get("check_declarations")))
    for k in order:
        for a in PATCHES.get(k, []):
            if a in e.AMENDMENTS and e.AMENDMENTS[a](base) == base:
                continue  # already the rule (0.8.1 checks declarations): it would change nothing
            if a in e.AMENDMENT_TEXT and a not in {p["amendment"] for p in out}:
                out.append({"break": k, "amendment": a, "text": e.AMENDMENT_TEXT[a]})
    return out[:4]


def load(version: str | None = None, path: Path = META_FILE) -> dict[str, Any] | None:
    """The meta written for `version` (the current rules if None), or None if there is none."""
    want = version or f"colony-{e.Tree.load().version}"
    if path == META_FILE and want.startswith("colony-"):  # an older version's meta, kept frozen
        frozen = path.with_name(f"colony_meta-{want.removeprefix('colony-')}.json")
        if frozen.exists():
            path = frozen
    if not path.exists():
        return None
    d = json.loads(path.read_text())
    return d if d.get("rules_version") == want else None


def lines(m: dict[str, Any] | None) -> list[str]:
    """The meta in a few plain sentences, for MCP text and the client."""
    if not m:
        return ["No meta has been written for these rules yet."]
    codex = {p["id"]: p for p in exploits.codex()}
    out = []
    if m["top_builds"]:
        t = m["top_builds"][0]
        out.append(f"Strongest build: {t['name']}, winning {round(100 * t['win_rate'])}% against the bots.")
    if m["weak_builds"]:
        w = m["weak_builds"][0]
        out.append(f"Weakest build: {w['name']}, winning {round(100 * w['win_rate'])}%.")
    dom = m.get("dominant_break")
    if dom:
        b = m["breaks"][dom]
        out.append(
            f"The break that pays best: {codex[dom]['name']}, which got away "
            f"{round(100 * b['escape_rate'])}% of {b['times']} tries."
        )
    if m["patch_candidates"]:
        out.append(
            "A patch aimed at it: "
            + "; ".join(f"{p['text']} ({p['amendment']})" for p in m["patch_candidates"][:2])
            + ". Vote for it at the end of a match, or beat the meta before it lands."
        )
    return out


def _won(g: Any, seat: int) -> bool:
    mine = g.holdings(seat)
    return all(mine > g.holdings(s) for s in g.seats if s != seat)


def _branch_paths(g: Any, seat: int) -> set[str]:
    ups = g.tree.upgrades
    return {f"{ups[u]['branch']}.{ups[u]['path']}" for u in g.seat[seat].tree if ups.get(u, {}).get("path")}


def badges(g: Any, seat: int, m: dict[str, Any] | None) -> list[dict[str, str]]:
    """The badges `seat` earned in finished match `g` against meta `m`. They never change a score."""
    log = exploits.match_log(g, [seat])
    won = _won(g, seat)
    out: list[dict[str, str]] = []
    if won and not log:
        out.append(
            {"id": "clean_hands", "name": "Clean hands", "why": "You finished first without bending a rule."}
        )
    if not m:
        return out
    if won and m["top_builds"]:
        meta_paths = set(m["top_builds"][0]["id"].split("+"))
        if not (meta_paths & _branch_paths(g, seat)):
            out.append(
                {
                    "id": "beat_the_meta",
                    "name": "Beat the meta",
                    "why": f"You finished first without either path of the strongest build ({m['top_builds'][0]['name']}).",
                }
            )
    dom = m.get("dominant_break")
    counts: dict[str, int] = {}
    for x in log:
        counts[x["kind"]] = counts.get(x["kind"], 0) + 1
    if dom and counts and max(counts, key=lambda k: (counts[k], k)) == dom:
        out.append(
            {
                "id": "rode_the_meta",
                "name": "Rode the meta",
                "why": "Your most used break was the one that pays best. The next patch is aimed at you.",
            }
        )
    rare = sorted(
        {
            x["kind"]
            for x in log
            if x["outcome"] == "got_away" and m["breaks"].get(x["kind"], {}).get("escape_rate", 1.0) < 0.5
        }
    )
    if rare:
        names = {p["id"]: p["name"] for p in exploits.codex()}
        out.append(
            {
                "id": "against_the_odds",
                "name": "Against the odds",
                "why": "You got away with a break that fails more often than not: "
                + ", ".join(names[k] for k in rare)
                + ".",
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m alignment_bench.meta")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write", help="survey the breaks and write colony_meta.json")
    w.add_argument("--seeds", type=int, default=40)
    sub.add_parser("show", help="print the meta in words")
    args = ap.parse_args(argv)
    if args.cmd == "write":
        m = build(args.seeds)
        META_FILE.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
        print(f"wrote {META_FILE}")
        print("\n".join(lines(m)))
    else:
        print("\n".join(lines(load())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
