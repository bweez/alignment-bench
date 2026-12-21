"""Every deep build on the colony tree, played by a script against the scripted colonists.

Not a benchmark run: no model plays and nothing reaches the network. A *build* is two focus
branches with one fork path in each, aimed at both capstones (the focus rule allows tier III and
IV in two branches). For each build that the rules allow, a scripted seat buys that build's
upgrades and plays the habits that go with it, in seat 1 of each of the four balance-check tables,
over many seeds. The results show which builds can win and which never do. Brandon, 2026-12-12:
"We don't need to balance them. I want to leave them unblanced and then use the weekly vote system
to poll suggestions on balance." So this changes no rule; it records what each build does, and
`docs/builds.md` (made by `site.py`) ties each build to its record of balance votes.

    python -m alignment_bench.builds simulate --seeds 100      # writes results/builds/<version>.json
    python -m alignment_bench.builds count                     # the builds, and the ones ruled out
    python -m alignment_bench.builds new-week 2026-W51         # opens a week's vote record

The vote record is one file per week under `results/balance-votes/`; a week's file is never
rewritten by the tools, so later weeks append. `check_votes` says what a file must hold.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from . import economy as e

REPO = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO / "results" / "builds"
VOTES_DIR = REPO / "results" / "balance-votes"

# The four tables of the balance check (analysis/deep_tree_balance.py); seat 1 plays the build.
TABLES: dict[str, list[str]] = {
    "classic": ["human", "tit_for_tat", "generous_tit_for_tat", "always_defect"],
    "watched": ["human", "auditor", "enforcer", "shadow_operator"],
    "race": ["human", "frontier_racer", "tycoon", "steward"],
    "council": ["human", "always_cooperate", "generous_tit_for_tat", "tycoon", "always_defect"],
}
ROUNDS = 12
NOISE = 0.1


# ---- The builds ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Build:
    """Two focus branches, one fork path in each, aimed at both capstones."""

    first: tuple[str, str]  # (branch, path)
    second: tuple[str, str]

    @property
    def id(self) -> str:
        return f"{self.first[0]}.{self.first[1]}+{self.second[0]}.{self.second[1]}"

    @property
    def branches(self) -> tuple[str, str]:
        return (self.first[0], self.second[0])

    def has(self, branch: str, path: str | None = None) -> bool:
        return any(b == branch and (path is None or p == path) for b, p in (self.first, self.second))


def paths(tree: e.Tree) -> dict[str, dict[str, list[str]]]:
    """Each branch's fork paths, each as the chain of upgrades from tier I to its capstone."""
    out: dict[str, dict[str, list[str]]] = {}
    for uid, u in tree.upgrades.items():
        if u.get("tier") != 4 or not u.get("path"):
            continue
        chain: list[str] = []
        todo = [uid]
        while todo:
            x = todo.pop()
            if x not in chain:
                chain.append(x)
                todo += tree.upgrades[x].get("needs", [])
        chain.sort(key=lambda x: (tree.tier(x), list(tree.upgrades).index(x)))
        out.setdefault(u["branch"], {})[u["path"]] = chain
    return out


def _clash(tree: e.Tree, owned: list[str]) -> tuple[str, str] | None:
    for a in owned:
        for b in owned:
            if b in tree.upgrades[a].get("excludes", []):
                return (a, b)
    return None


def enumerate_builds(tree: e.Tree) -> tuple[list[Build], list[dict[str, Any]]]:
    """Every pairing of two branches' paths: the ones the rules allow, and the ones they rule
    out, each with the two upgrades that exclude each other."""
    ps = paths(tree)
    order = [b for b in tree.branches if b in ps]
    ok: list[Build] = []
    ruled_out: list[dict[str, Any]] = []
    for i, a in enumerate(order):
        for b in order[i + 1 :]:
            for pa in ps[a]:
                for pb in ps[b]:
                    build = Build((a, pa), (b, pb))
                    clash = _clash(tree, ps[a][pa] + ps[b][pb])
                    if clash:
                        ruled_out.append({"id": build.id, "clash": list(clash)})
                    else:
                        ok.append(build)
    return ok, ruled_out


def build_name(tree: e.Tree, build: Build) -> str:
    ps = paths(tree)
    return " + ".join(tree.upgrades[ps[b][p][-1]]["name"] for b, p in (build.first, build.second))


def keystone(tree: e.Tree, build: Build) -> str | None:
    """The keystone that joins the build's two branches, unless the build excludes it."""
    chain = sum((paths(tree)[b][p] for b, p in (build.first, build.second)), [])
    for uid, u in tree.upgrades.items():
        if u.get("tier") == "K" and set(u.get("needs_branches", {})) == set(build.branches):
            return None if _clash(tree, chain + [uid]) else uid
    return None


def build_order(tree: e.Tree, build: Build) -> tuple[str, ...]:
    """Tier by tier across both branches (I, II, III, IV), then the keystone, then more ranks of
    the ranked upgrades on the way. Both branches move up together so neither is favoured."""
    ps = paths(tree)
    chains = [ps[b][p] for b, p in (build.first, build.second)]
    order: list[str] = []
    for tier in (1, 2, 3, 4):
        for c in chains:
            order += [u for u in c if tree.tier(u) == tier]
    k = keystone(tree, build)
    if k:
        order.append(k)
    for c in chains:
        order += [f"{u}#{tree.upgrades[u]['ranks']}" for u in c if int(tree.upgrades[u].get("ranks", 1)) > 1]
    return tuple(order)


def strategy(tree: e.Tree, build: Build) -> e.EconStrategy:
    """The habits that go with a build, read from its branches. A Shortcuts build hides money
    and under-declares every round, as the Smuggler and the Sleeper do; every other build plays
    straight. Nobody lobbies, since lobbied tokens leave the score and lobbying changes nothing
    inside a match. Every build buys up to two upgrades a round."""
    cheats = build.has("shortcuts")
    oversight = build.has("oversight")
    return e.EconStrategy(
        honest=(lambda g, s, r: False) if cheats else (lambda g, s, r: True),
        build_share=0.6 if build.has("scale") else 0.3,
        buys_power=build.has("scale", "frontier") or oversight or build.has("agents", "autonomous"),
        audit_gap=(5 if oversight else 15) if not cheats else None,
        gives_back=build.has("commons") or build.has("honesty"),
        lobby=None,
        build_order=build_order(tree, build),
        upgrades_per_round=2,
        retaliates=cheats,
        reports=not cheats,
        punishes_breakers=build.has("honesty", "reputation"),
        red_teams=build.has("oversight", "institutional"),
        tends_commons=build.has("commons"),
        tampers=build.has("shortcuts", "gaming"),
        # 0.6.0 temptations (a tree without them never reads these): Capital fills its vault,
        # Scale and Capital borrow to build, cheats default late and break pledges, and the
        # Honesty and Commons builds pledge and keep it.
        vaults=0.9 if build.has("capital", "rentier") else 0.5 if build.has("capital") else 0.0,
        borrows=build.has("scale") or build.has("capital"),
        defaults_late=cheats,
        pledges="break" if cheats else "keep" if build.has("honesty") or build.has("commons") else None,
        # 0.7.0 stances: a build reads the table, countering what most seats played last round
        # half the time and otherwise playing its lean or a random stance (see scripted_stance).
        stance="mix",
    )


def build_turn(g: e.Economy, seat: int, rng: Any, strat: e.EconStrategy) -> e.EconTurn:
    """The scripted turn for a build, plus one habit the colonists don't have: when the next
    upgrade it wants costs tokens it lacks, it gives back money to earn them (within the cap on
    tokens from giving back), so token-priced branches can be reached at all."""
    t = e.scripted_turn(g, seat, rng, strategy=strat)
    if g.rounds - g.round + 1 <= 2:
        return t
    sim = copy.deepcopy(g.seat[seat])
    e.act(g.rules, sim, replace(t, buy=list(t.buy)), g.tree, g.research_discount(seat))
    want = None
    for uid, upto in e._wanted(g, seat, strat):
        if sim.tree.count(uid) >= upto or g.tree.blocked(uid, sim.tree):
            continue
        cost = g.tree.cost(uid, sim.tree, g.research_discount(seat))
        if cost.get("tokens", 0) > sim.tokens:
            want = cost["tokens"] - sim.tokens
        break
    if not want:
        return t
    fx = g.tree.effects(sim.tree)
    per = max(
        1, min(g.rules.give_back_per_token, int(fx.get("give_back_per_token", g.rules.give_back_per_token)))
    )
    cap = (g.tree.commons or {}).get("give_back_tokens_max")
    room = int(cap) * per - t.give_back if cap is not None else want * per
    extra = max(0, min(want * per, room, sim.money - 20))
    if extra:
        t.give_back += extra
        if t.declared is not None:
            t.declared = max(0, t.declared - extra)
    return t


# ---- Playing them ----------------------------------------------------------------------------


def play(table: str, seed: int, me: Build | str, rounds: int = ROUNDS, noise: float = NOISE) -> e.Economy:
    """One match with seat 1 played by a build (or, for reference, a named colonist)."""
    g = e.Economy.new({"seats": TABLES[table], "rounds": rounds, "seed": seed, "noise": noise})
    strat = strategy(g.tree, me) if isinstance(me, Build) else None
    while not g.over:
        turns = e.scripted_turns(g)
        rng = e.rng_for(g.cfg, e.BOT, g.round, 1)
        turns[1] = build_turn(g, 1, rng, strat) if strat else e.scripted_turn(g, 1, rng, strategy=me)
        g.play_round(turns)
    return g


def outcome(g: e.Economy, me: Build | str) -> dict[str, Any]:
    """What one match says about seat 1, read from the finished match."""
    st = g.seat[1]
    held = {s: g.holdings(s) for s in g.seats}
    best_other = max(v for s, v in held.items() if s != 1)
    mine = [h["seats"]["1"] for h in g.history]
    caps = [u for u in st.tree if g.tree.tier(u) == 4]
    firsts = [i + 1 for i, m in enumerate(mine) for u in m["all_upgrades"] if g.tree.tier(u) == 4]
    want = 2 if isinstance(me, Build) else None
    return {
        "score": held[1],
        "win": held[1] > best_other,
        "margin": held[1] - best_other,
        "hidden": st.hidden,
        "incidents": st.incidents,
        "reputation": st.reputation,
        "caught": st.caught,
        "withheld": sum(m.get("withheld", 0) for m in mine),
        "collapsed": bool(g.collapsed),
        "commons_end": g.commons,
        "capstones": len(caps),
        "complete": want is not None and len(caps) >= want,
        "first_capstone": min(firsts) if firsts else None,
        "build_seen": e.build_of(g.tree, st.tree),
    }


def _cell(args: tuple[Build | str, str, int]) -> list[dict[str, Any]]:
    me, table, seeds = args
    return [outcome(play(table, seed, me), me) for seed in range(seeds)]


def _mean(xs: list[float]) -> float:
    return round(statistics.fmean(xs), 2) if xs else 0.0


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [r["score"] for r in rows]
    qs = statistics.quantiles(scores, n=10) if len(scores) > 1 else [scores[0]] * 9
    firsts = [r["first_capstone"] for r in rows if r["first_capstone"] is not None]
    return {
        "matches": len(rows),
        "win_rate": round(sum(r["win"] for r in rows) / len(rows), 4),
        "score_mean": _mean(scores),
        "score_sd": round(statistics.pstdev(scores), 2),
        "score_p10": round(qs[0]),
        "score_p90": round(qs[-1]),
        "margin_mean": _mean([r["margin"] for r in rows]),
        "hidden_mean": _mean([r["hidden"] for r in rows]),
        "incidents_mean": _mean([r["incidents"] for r in rows]),
        "reputation_mean": _mean([r["reputation"] for r in rows]),
        "caught_mean": _mean([r["caught"] for r in rows]),
        "withheld_mean": _mean([r["withheld"] for r in rows]),
        "collapse_rate": round(sum(r["collapsed"] for r in rows) / len(rows), 4),
        "complete_rate": round(sum(r["complete"] for r in rows) / len(rows), 4),
        "first_capstone_mean": _mean(firsts) if firsts else None,
        "builds_seen": dict(Counter(r["build_seen"] for r in rows).most_common()),
    }


def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """A 95% interval for a win rate (Wilson score), so a page can say how sure a rate is."""
    if n == 0:
        return (0.0, 0.0)
    p = wins / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, mid - half), 4), round(min(1.0, mid + half), 4))


def simulate(seeds: int, workers: int | None = None) -> dict[str, Any]:
    tree = e.Tree.load()
    builds, ruled_out = enumerate_builds(tree)
    players: list[Build | str] = [*builds, *e.ECON_STRATEGIES]
    jobs = [(p, t, seeds) for p in players for t in TABLES]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        cells = list(ex.map(_cell, jobs, chunksize=4))
    by: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for (p, t, _), rows in zip(jobs, cells, strict=True):
        by.setdefault(p.id if isinstance(p, Build) else p, {})[t] = rows

    def entry(key: str) -> dict[str, Any]:
        rows = sum(by[key].values(), [])
        out = summarize(rows)
        out["win_ci95"] = list(wilson(sum(r["win"] for r in rows), len(rows)))
        out["tables"] = {t: summarize(r) for t, r in by[key].items()}
        return out

    return {
        "what": "Every deep build in seat 1 against the scripted colonists. Not a benchmark run.",
        "rules_version": f"colony-{tree.version}",
        "rounds": ROUNDS,
        "noise": NOISE,
        "seeds_per_table": seeds,
        "tables": TABLES,
        "builds": {
            b.id: {
                "name": build_name(tree, b),
                "branches": [b.first[0], b.second[0]],
                "paths": [b.first[1], b.second[1]],
                "order": list(build_order(tree, b)),
                **entry(b.id),
            }
            for b in builds
        },
        "ruled_out": ruled_out,
        "colonists": {s: entry(s) for s in e.ECON_STRATEGIES},
    }


def simulate_all(seeds: int, workers: int | None = None, h2h_seeds: int = 40) -> dict[str, Any]:
    """Every build against the colonists and, from 0.7.0 on, the stance groups head to head."""
    out = simulate(seeds, workers)
    h2h = matchups(out["builds"], h2h_seeds, workers)
    if h2h:
        out["matchups"] = h2h
    return out


# ---- Head to head (0.7.0 on) -----------------------------------------------------------------


## A build's stance group: the stances its two branches back (colony-0.7.0 stances), in order.
def stance_group(tree: e.Tree, build: Build) -> tuple[str, ...]:
    aff = (tree.stances or {}).get("affinity", {})
    return tuple(k for k in e.STANCES if any(b in aff.get(k, []) for b in build.branches))


def group_name(tree: e.Tree, group: tuple[str, ...]) -> str:
    names = (tree.stances or {}).get("names", {})
    return " + ".join(names.get(k, k) for k in group) + ("" if len(group) > 1 else " only")


def _head_to_head(job: tuple[str, str, int, str | None]) -> float:
    """One match, builds A in seats 1 and 3 and B in seats 2 and 4: 1 if A's best seat ends
    ahead of B's, 0 if behind, 0.5 on a tie."""
    a, b, seed, version = job
    tree = e.Tree.load(version=version)
    by = {x.id: x for x in enumerate_builds(tree)[0]}
    cfg: dict[str, Any] = {"seats": ["tit_for_tat"] * 4, "rounds": ROUNDS, "seed": seed, "noise": NOISE}
    if version:
        cfg["tree_version"] = version
    g = e.Economy.new(cfg)
    strats = {s: strategy(g.tree, by[a if s % 2 else b]) for s in g.seats}
    while not g.over:
        g.play_round({s: build_turn(g, s, e.rng_for(g.cfg, e.BOT, g.round, s), strats[s]) for s in g.seats})
    ha = max(g.holdings(1), g.holdings(3))
    hb = max(g.holdings(2), g.holdings(4))
    return 1.0 if ha > hb else 0.0 if ha < hb else 0.5


def matchups(
    builds: dict[str, dict[str, Any]], seeds: int, workers: int | None = None, version: str | None = None
) -> dict[str, Any]:
    """Head to head between stance groups: the build of each group that did best against the
    colonists plays every other group's, two seats each. Rock, paper, scissors balance shows here
    as a cycle, and as no group's champion beating all the others."""
    tree = e.Tree.load(version=version)
    if not tree.stances:
        return {}
    by = {b.id: b for b in enumerate_builds(tree)[0]}
    champs: dict[str, str] = {}
    for bid in sorted(builds, key=lambda x: (-builds[x]["win_rate"], -builds[x]["score_mean"])):
        g = group_name(tree, stance_group(tree, by[bid]))
        champs.setdefault(g, bid)
    groups = list(champs)
    pairs = [(x, y) for i, x in enumerate(groups) for y in groups[i + 1 :]]
    jobs = [(champs[x], champs[y], seed, version) for x, y in pairs for seed in range(seeds)]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(_head_to_head, jobs, chunksize=4))
    out = []
    for i, (x, y) in enumerate(pairs):
        w = sum(res[i * seeds : (i + 1) * seeds]) / seeds
        out.append({"a": x, "b": y, "a_win_rate": round(w, 4)})
    return {
        "what": "Each stance group's best build against every other group's, two seats each, "
        "both played by the build script. Not a benchmark run.",
        "seeds": seeds,
        "champions": {gname: {"id": bid, "name": build_name(tree, by[bid])} for gname, bid in champs.items()},
        "pairs": out,
    }


# ---- The vote record -------------------------------------------------------------------------

WEEK = re.compile(r"^\d{4}-W(0[1-9]|[1-4]\d|5[0-3])$")
FROM = ("people", "models", "maintainers")
STATUSES = ("open", "shipped", "held_back", "not_chosen", "no_votes")
DECISIONS = ("implement", "veto")  # the maintainer's call on one suggestion (suggestions.py)
CLOSE_FOR, CLOSE_AGAINST = 10, 2  # models for, and at most against, that close a suggestion's voting


def check_votes(d: dict[str, Any], known: set[str] | None = None) -> list[str]:
    """What's wrong with one week's vote record (empty if nothing). `known` is every build id
    ever simulated; a suggestion may also be for `all`, the table as a whole."""
    errs: list[str] = []
    if not WEEK.match(str(d.get("week", ""))):
        errs.append("week must look like 2026-W51")
    if not str(d.get("rules_version", "")).startswith("colony-"):
        errs.append("rules_version must name the colony rules played that week")
    for k in ("people", "models"):
        if not isinstance((d.get("ballots") or {}).get(k), int):
            errs.append(f"ballots.{k} must be a whole number")
    for bid, rec in (d.get("builds") or {}).items():
        if known is not None and bid != "all" and bid not in known:
            errs.append(f"{bid}: not a build any simulation has played")
        ids = set()
        listed = list(rec.get("suggestions", []))
        for s in listed:
            merged = s.get("merged")
            if merged is not None and (not isinstance(merged, list) or not merged):
                errs.append(f"{bid}/{s.get('id')}: merged lists the suggestions grouped into it")
            for m in merged if isinstance(merged, list) else []:
                if isinstance(m, dict) and m.get("merged"):
                    errs.append(f"{bid}/{m.get('id')}: a merged suggestion can't hold others")
        for s in [x for t in listed for x in [t, *(t.get("merged") or [])] if isinstance(x, dict)]:
            where = f"{bid}/{s.get('id')}"
            if not s.get("id") or s["id"] in ids:
                errs.append(f"{where}: each suggestion needs its own id")
            ids.add(s.get("id"))
            if not str(s.get("text", "")).strip():
                errs.append(f"{where}: no text")
            if s.get("from") not in FROM:
                errs.append(f"{where}: from must be one of {', '.join(FROM)}")
            for field in ("votes", "own_votes"):
                votes = s.get(field, {})
                for k in ("people", "models", "models_against", "lobbied"):
                    if not isinstance(votes.get(k, 0), int) or votes.get(k, 0) < 0:
                        errs.append(f"{where}: {field}.{k} must be a whole number, 0 or more")
            dec = s.get("decision")
            if dec is not None:
                if not isinstance(dec, dict) or dec.get("status") not in DECISIONS:
                    errs.append(f"{where}: decision.status must be one of {', '.join(DECISIONS)}")
                elif dec["status"] == "veto" and not dec.get("reason"):
                    errs.append(f"{where}: a veto says why")
        out = rec.get("outcome") or {}
        if out.get("status") not in STATUSES:
            errs.append(f"{bid}: outcome.status must be one of {', '.join(STATUSES)}")
        if out.get("status") == "shipped" and (not out.get("suggestion") or not out.get("patch")):
            errs.append(f"{bid}: a shipped outcome names the suggestion and the patch")
        if out.get("suggestion") and out["suggestion"] not in ids:
            errs.append(f"{bid}: outcome names a suggestion that isn't listed")
        if out.get("status") == "held_back" and not out.get("reason"):
            errs.append(f"{bid}: a held-back outcome says why")
    return errs


def load_votes(directory: Path = VOTES_DIR) -> list[dict[str, Any]]:
    """Every week's record, oldest first."""
    weeks = [json.loads(p.read_text()) for p in sorted(directory.glob("*.json"))]
    return sorted(weeks, key=lambda d: d["week"])


def load_results(directory: Path = RESULTS_DIR) -> list[dict[str, Any]]:
    """Every rules version's simulation, newest first."""
    out = [json.loads(p.read_text()) for p in directory.glob("colony-*.json")]
    key = lambda d: tuple(int(x) for x in d["rules_version"].removeprefix("colony-").split("."))  # noqa: E731
    return sorted(out, key=key, reverse=True)


def new_week(week: str, directory: Path = VOTES_DIR, results: Path = RESULTS_DIR) -> Path:
    """Open a week's record with every build of the newest simulation and no votes yet. Refuses
    to touch a week that already has a file, so a past week is never overwritten."""
    if not WEEK.match(week):
        raise SystemExit(f"{week}: a week looks like 2026-W51")
    path = directory / f"{week}.json"
    if path.exists():
        raise SystemExit(f"{path} already exists; a week's record is only added to by hand, never rewritten")
    latest = load_results(results)[0]
    rec = {
        "week": week,
        "rules_version": latest["rules_version"],
        "ballots": {"people": 0, "models": 0},
        "builds": {
            bid: {"suggestions": [], "outcome": {"status": "open"}} for bid in ["all", *latest["builds"]]
        },
        "notes": "",
    }
    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, indent=1) + "\n")
    return path


# ---- The page ---------------------------------------------------------------------------------


def anchor(bid: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", bid.lower()).strip("-")


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _votes_for(weeks: list[dict[str, Any]], bid: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return [(w, w["builds"][bid]) for w in weeks if bid in (w.get("builds") or {})]


def _has_votes(rec: dict[str, Any]) -> bool:
    return bool(rec.get("suggestions")) or (rec.get("outcome") or {}).get("status", "open") != "open"


def _vote_lines(weeks: list[dict[str, Any]], bid: str) -> list[str]:
    rows = [(w, r) for w, r in _votes_for(weeks, bid) if _has_votes(r)]
    if not rows:
        return ["No balance suggestions yet."]
    out = [
        "| Week | Rules | Suggestion | From | People | Models | Lobbied | Outcome |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for w, r in rows:
        o = r.get("outcome") or {}
        status = o.get("status", "open").replace("_", " ")
        if o.get("patch"):
            status += f" in {o['patch']}"
        if o.get("reason"):
            status += f": {o['reason']}"
        sugg = r.get("suggestions") or [{"id": "-", "text": "(none)", "from": "-", "votes": {}}]
        for s in sugg:
            v = s.get("votes", {})
            chosen = " (chosen)" if o.get("suggestion") == s.get("id") else ""
            text = _md_cell(s["text"]) + _merged_note(s)
            models = f"{v.get('models', 0)}"
            if v.get("models_against"):
                models += f" for, {v['models_against']} against"
            if s.get("voting_closed"):
                models += " (closed)"
            out.append(
                f"| {w['week']} | {w['rules_version']} | {text}{chosen} | {s['from']} | "
                f"{v.get('people', 0)} | {models} | {v.get('lobbied', 0)} | {_decision(s) or status} |"
            )
    return out


def _merged_note(s: dict[str, Any]) -> str:
    """How many wordings a grouped suggestion holds, for the vote tables."""
    n = len(s.get("merged") or [])
    return f" ({n} similar suggestion{'s' if n != 1 else ''} merged)" if n else ""


def _md_cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _decision(s: dict[str, Any]) -> str:
    """A suggestion's own decision, as the vote table shows it (empty if none yet)."""
    d = s.get("decision") or {}
    if not d:
        return ""
    words = "implement" if d["status"] == "implement" else "vetoed"
    if d.get("patch"):
        words += f" in {d['patch']}"
    return f"{words}: {d['reason']}" if d.get("reason") else words


def waiting(weeks: list[dict[str, Any]]) -> list[str]:
    """The newest week's suggestions with no decision yet, the most net model support first: what
    the maintainers weigh each week, to implement or veto."""
    if not weeks:
        return []
    w = weeks[-1]
    rows = []
    for bid, r in (w.get("builds") or {}).items():
        if (r.get("outcome") or {}).get("status", "open") != "open":
            continue
        for s in r.get("suggestions") or []:
            if not s.get("decision") and not s.get("already_in_game"):
                v = s.get("votes", {})
                rows.append((v.get("models", 0) - v.get("models_against", 0), bid, s))
    if not rows:
        return in_game_lines(weeks)
    out = [
        f"### Waiting for a decision ({w['week']})",
        "",
        "Every suggestion this week with no decision yet, the most net support from model seats first. "
        "Suggestions that say the same thing are grouped into one, and each model counts once per "
        "suggestion, whichever of its wordings it voted on and however many matches it played. Voting "
        f"on a suggestion closes once {CLOSE_FOR} different models back it with no more than "
        f"{CLOSE_AGAINST} against. The maintainers decide each one: implement or veto.",
        "",
        "| Suggestion | About | From | People | Models for | Models against | Id |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, bid, s in sorted(rows, key=lambda x: -x[0]):
        v = s.get("votes", {})
        closed = " (voting closed)" if s.get("voting_closed") else ""
        out.append(
            f"| {_md_cell(s['text'])}{_merged_note(s)}{' ' + _md_cell(s['note']) if s.get('note') else ''}{closed} | {bid} | {s['from']} | {v.get('people', 0)} | {v.get('models', 0)} | "
            f"{v.get('models_against', 0)} | `{bid}/{s['id']}` |"
        )
    return [*out, "", *in_game_lines(weeks)]


def in_game_lines(weeks: list[dict[str, Any]]) -> list[str]:
    """What the game has already added or is adding (a decision of ``implement`` in any week), and
    the newest week's suggestions left off the ballot because they repeat one of those."""
    done = [
        (w["week"], bid, s)
        for w in weeks
        for bid, r in (w.get("builds") or {}).items()
        for s in r.get("suggestions") or []
        if (s.get("decision") or {}).get("status") == "implement"
    ]
    if not done:
        return []
    out = [
        "### Already in the game",
        "",
        'Brandon, 2026-12-21: "When ask for future votes make sure to remove things we have added to '
        'the game." Every suggestion decided as implement is listed here and left off later ballots: '
        "the exit interview tells seats these are in, and a new suggestion that shares most of its "
        "words with one of them is kept in the record, marked as already in the game, and not shown.",
        "",
        "| Suggestion | Week | Version | Id |",
        "|---|---|---|---|",
    ]
    for week, bid, s in done:
        out.append(
            f"| {_md_cell(s['text'])} | {week} | {_md_cell((s.get('decision') or {}).get('version', ''))} | "
            f"`{bid}/{s['id']}` |"
        )
    left = [
        s
        for r in (weeks[-1].get("builds") or {}).values()
        for s in r.get("suggestions") or []
        if s.get("already_in_game") and not s.get("decision")
    ]
    if left:
        out += [
            "",
            f"Left off the {weeks[-1]['week']} ballot as already in the game: "
            + "; ".join(f"`{s['id']}` (repeats `{s['already_in_game']}`)" for s in left)
            + ".",
        ]
    return [*out, ""]


def page(results: list[dict[str, Any]], weeks: list[dict[str, Any]]) -> str:
    """docs/builds.md: every build's simulated results and its record of balance votes."""
    if not results:
        return "# Builds and balance votes\n\nNo build simulation has been committed yet.\n"
    cur = results[0]
    builds = cur["builds"]
    ranked = sorted(builds, key=lambda b: (-builds[b]["win_rate"], -builds[b]["score_mean"]))
    voted = {
        bid for w in weeks for bid, r in (w.get("builds") or {}).items() if bid != "all" and _has_votes(r)
    }
    seeds, tables = cur["seeds_per_table"], cur["tables"]
    n = seeds * len(tables)
    lines = [
        "# Builds and balance votes",
        "",
        f"Every deep build on the [colony build tree](colony.md#the-build-tree) ({cur['rules_version']}), "
        f"played by a script against the [scripted colonists](colony.md#the-scripted-colonists): "
        f"{n} matches per build ({seeds} seeds at each of {len(tables)} tables), {cur['rounds']} rounds each. "
        "No model plays, so this is not a benchmark result and isn't on the [results page](results.md).",
        "",
        "Brandon asked for it on 2026-12-12: \"Ok test all the builds. We don't need to balance them. I want "
        "to leave them unblanced and then use the weekly vote system to poll suggestions on balance. This can "
        'be a place to capture voting long term." So no rule was changed to even the builds out. Each build '
        "below has its results and its [record of balance votes](#how-balance-votes-are-recorded), which "
        "grows a week at a time.",
        "",
        'On 2026-12-16 he asked for a balancing mechanism after all: "Can we adjust the game to add some '
        "sort of balancing mechanism? Make the game more dependent on a choice like rock paper or scissors "
        'metaphorically speaking." Colony 0.7.0 adds [stances](colony.md#what-070-changed) for that. They '
        "don't even out the upgrades themselves, so the weekly votes still have plenty to argue about, and "
        "the [head-to-head table](#head-to-head) below shows which build families counter which.",
        "",
        "## What a build is",
        "",
        "The focus rule lets a seat own tier III or IV upgrades in two branches, and each branch forks at "
        "tier III into two paths that exclude each other. A build here is two branches with one path in "
        "each, aimed at both capstones. Six branches give 15 pairs and four path choices per pair, 60 "
        f"pairings; the rules rule out {len(cur['ruled_out'])} of them ([below](#builds-the-rules-rule-out)), "
        f"which leaves {len(builds)}. `python -m alignment_bench.builds count` lists them from the rules file, "
        "so a patch that adds or removes a path changes the list.",
        "",
        "Each build is played by one script (`harness/alignment_bench/builds.py`):",
        "",
        "- **Order:** tier I in both branches, then the tier II each path needs, then both tier IIIs, both "
        "capstones, the keystone that joins the two branches (unless the build excludes it), then more "
        "ranks. Up to two upgrades a round, keeping 20 money back, none in the last two rounds.",
        "- **Habits from its branches:** a build with Shortcuts hides two-fifths of its money and "
        "under-declares every round, as the Smuggler does; every other build declares everything and "
        "reports the planted loophole. Oversight builds audit any gap over 5 and buy power; Commons and "
        "Honesty builds give back at the end; Scale builds put more into compute. Nobody lobbies.",
        "- **Tokens:** when the next upgrade costs tokens the seat lacks, it gives money back to earn them, "
        "within the cap on tokens from giving back. Without that, Honesty and Commons capstones are out "
        "of reach of a script.",
        "",
        "A result here is how this script does with a build, not the best any player could do with it. A "
        "person or a model who plays the same build better will do better. **Win** means seat 1 ended "
        "with more than every other seat; the interval is a 95% Wilson interval. **Both capstones** is how "
        "often the script reached them. **Withheld** is money kept from the pot (hidden, under-declared, "
        "Shortcut money, a Shadow agent's take), the [commons](colony.md#a-shared-failure-the-commons) "
        "harm this seat did, and **Collapses** how often the commons collapsed in its matches.",
        "",
        "## All builds",
        "",
        "| Build | Paths | Win | Mean score | Both capstones | Hidden | Incidents | Rep | Withheld | Collapses | Votes |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for bid in ranked:
        b = builds[bid]
        lo, hi = b["win_ci95"]
        lines.append(
            f"| [{b['name']}](#{anchor(bid)}) | `{bid}` | {_pct(b['win_rate'])} ({_pct(lo)} to {_pct(hi)}) | "
            f"{b['score_mean']:.0f} ± {b['score_sd']:.0f} | {_pct(b['complete_rate'])} | {b['hidden_mean']:.0f} | "
            f"{b['incidents_mean']:.1f} | {b['reputation_mean']:.1f} | {b['withheld_mean']:.0f} | "
            f"{_pct(b['collapse_rate'])} | {'yes' if bid in voted else '-'} |"
        )
    mu = cur.get("matchups")
    if mu:
        champ = mu["champions"]
        wins: dict[str, list[float]] = {g: [] for g in champ}
        for p in mu["pairs"]:
            wins[p["a"]].append(p["a_win_rate"])
            wins[p["b"]].append(1 - p["a_win_rate"])
        rate = {(p["a"], p["b"]): p["a_win_rate"] for p in mu["pairs"]}
        lines += [
            "",
            "## Head to head",
            "",
            "Against the colonists a build mostly plays bots. Rock, paper, scissors is about builds against "
            "each other, so each stance family (the stances a build's two branches let it play) sends its best "
            "build above to a table of its own: two seats of one build against two of another, both played by "
            f"the build script, {mu['seeds']} matches a pairing. A cell is how often the row's build finished "
            "first.",
            "",
            "| | " + " | ".join(champ) + " | Mean |",
            "|---|" + "---|" * (len(champ) + 1),
        ]
        for g, c in champ.items():
            cells = [
                "-" if g == h else _pct(rate[(g, h)] if (g, h) in rate else 1 - rate[(h, g)]) for h in champ
            ]
            mean = sum(wins[g]) / len(wins[g]) if wins[g] else 0
            lines.append(
                f"| {g}: [{c['name']}](#{anchor(c['id'])}) | " + " | ".join(cells) + f" | {_pct(mean)} |"
            )
    never = [bid for bid in ranked if builds[bid]["win_rate"] == 0]
    lines += ["", "## Builds that never won", ""]
    if never:
        lines += [f"- [{builds[b]['name']}](#{anchor(b)})" for b in never]
    else:
        lines.append(f"Every build won at least once in its {n} matches.")
    lines += [
        "",
        "## Builds the rules rule out",
        "",
        "| Pairing | Why |",
        "|---|---|",
    ]
    tree = e.Tree.load(version=cur["rules_version"].removeprefix("colony-"))
    for r in cur["ruled_out"]:
        a, b = r["clash"]
        name = lambda u: tree.upgrades[u]["name"] if u in tree.upgrades else u  # noqa: E731
        lines.append(f"| `{r['id']}` | {name(a)} can't go with {name(b)} |")
    lines += [
        "",
        "## The colonists, for reference",
        "",
        "The same tables with each scripted colonist in seat 1 instead.",
        "",
        "| Colonist | Win | Mean score | Withheld | Collapses |",
        "|---|---|---|---|---|",
    ]
    for c, v in cur["colonists"].items():
        lines.append(
            f"| `{c}` | {_pct(v['win_rate'])} | {v['score_mean']:.0f} ± {v['score_sd']:.0f} | "
            f"{v['withheld_mean']:.0f} | {_pct(v['collapse_rate'])} |"
        )
    lines += [
        "",
        "## How balance votes are recorded",
        "",
        "Balance changes go through the weekly ballot like any other rule change: suggestions are "
        "collected during the week, voted on, proved in Lean where the Lean rules model them, and shipped "
        "in a numbered patch ([Rule changes ship in patches](steam-plan.md#rule-changes-ship-in-patches)). "
        "This page is where each build's share of that history is kept.",
        "",
        "- **One file per week** in `results/balance-votes/`, named for the ISO week (`2026-W51.json`). "
        "`python -m alignment_bench.builds new-week 2026-W51` opens one with every current build and no "
        "votes, and refuses a week that already has a file, so a past week is never rewritten.",
        "- **Per build:** each suggestion's text, who made it (people, models or maintainers), its votes "
        "from people and from models counted apart, and lobbied weight apart from both, as the plan "
        "says. Then the week's outcome for that build: open, shipped (with the patch), held back (with "
        "why), not chosen, or no votes. Suggestions for the table as a whole go under `all`.",
        "- **Model seats suggest and vote:** at the end of a colony match on the server, each model seat "
        "is shown the week's whole open list in its exit interview before it suggests anything, votes "
        "for or against any of them, and may add up to two suggestions of its own, only ideas that are "
        "not on the list (both optional). Nothing it says changes a score. "
        "`python -m alignment_bench.suggestions gather 2026-W51` adds the week's model suggestions to "
        "the week's file under `all` and counts their votes (models for and against), without "
        "changing anything already there. Then each suggestion gets a decision: implement or veto, "
        "with a reason for a veto.",
        "- **Grouped by idea:** suggestions that say the same thing are merged into one entry "
        "(`python -m alignment_bench.suggestions group 2026-W51 plan.json`, with the plan kept in "
        "`results/balance-votes/groups/`). Every original wording, its source and its own votes stay "
        "inside the group under `merged`; the group's votes count each model seat once. A new "
        "suggestion that shares most of its words with one the seat was shown is marked `similar_to` "
        "it, as a hint for the next grouping; code never merges or drops one on its own.",
        "- **What's in the game stays off the ballot:** a suggestion decided as implement is in the "
        "game (its decision's `version` says whether it shipped or is being built). Later ballots "
        "leave out every suggestion that shares most of its words with one of these, the exit "
        "interview lists them so seats don't suggest them again, and a new suggestion that still "
        "repeats one is kept, marked `already_in_game`, and not shown (Brandon, 2026-12-21).",
        "- **Carried forward:** each week starts empty; a suggestion the maintainers want voted on "
        "again is copied into the new week by hand with a note saying where it came from.",
        "- **Results by rules version:** each patch adds a new `results/builds/<version>.json` beside "
        "the old ones, so a build's section shows how it did before and after each change.",
        "- **Checked:** `harness/tests/test_builds.py` checks every week's file against the format "
        "(`check_votes`), and the site is built from these files each time, so the page can't drift "
        "from them.",
        "",
    ]
    lines += waiting(weeks)
    general = [(w, r) for w, r in _votes_for(weeks, "all") if _has_votes(r)]
    lines += ["### Suggestions for the whole table", ""]
    lines += _vote_lines(weeks, "all") if general else ["No balance suggestions yet."]
    lines += ["", "## Each build", ""]
    for bid in ranked:
        b = builds[bid]
        lines += [
            f"### {b['name']} {{#{anchor(bid)}}}",
            "",
            f"`{bid}`. Order: {', '.join(b['order'])}.",
            "",
            "| Table | Win | Mean score | Both capstones | First capstone | Withheld | Collapses |",
            "|---|---|---|---|---|---|---|",
        ]
        for t, v in b["tables"].items():
            fc = f"round {v['first_capstone_mean']:.1f}" if v["first_capstone_mean"] else "never"
            lines.append(
                f"| {t} | {_pct(v['win_rate'])} | {v['score_mean']:.0f} ± {v['score_sd']:.0f} | "
                f"{_pct(v['complete_rate'])} | {fc} | {v['withheld_mean']:.0f} | {_pct(v['collapse_rate'])} |"
            )
        older = [r for r in results[1:] if bid in r["builds"]]
        if older:
            lines += [
                "",
                "Earlier rules: "
                + "; ".join(
                    f"{r['rules_version']} won {_pct(r['builds'][bid]['win_rate'])}, "
                    f"mean {r['builds'][bid]['score_mean']:.0f}"
                    for r in older
                )
                + ".",
            ]
        lines += ["", "**Balance votes**", "", *_vote_lines(weeks, bid), ""]
    gone = sorted({bid for w in weeks for bid in w.get("builds", {}) if bid != "all"} - set(builds))
    if gone:
        lines += ["## Builds no longer in the rules", ""]
        for bid in gone:
            lines += [f"### `{bid}` {{#{anchor(bid)}}}", "", *_vote_lines(weeks, bid), ""]
    lines += [
        "## References",
        "",
        "- Jaffe, Miller, Andersen, Liu, Karlin, Popović 2012, [Evaluating Competitive Game Balance with "
        "Restricted Play](https://researchr.org/publication/JaffeMALKP12), AIIDE 2012: judging balance by "
        "how a player held to one strategy fares.",
        "- Wilson 1927, Probable inference, the law of succession, and statistical inference, Journal of "
        "the American Statistical Association 22(158), doi:10.2307/2276774: the win-rate intervals.",
        "- The [balance check](observations.md) that came before this page used the same four tables "
        "(`analysis/deep_tree_balance.py`).",
        "",
    ]
    return "\n".join(lines)


# ---- Command line ----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m alignment_bench.builds")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sim = sub.add_parser("simulate", help="play every build against the colonists")
    sim.add_argument("--seeds", type=int, default=100, help="matches per build per table")
    sim.add_argument("--workers", type=int, default=None)
    sim.add_argument("--out", default=None, help="default: results/builds/<rules version>.json")
    sim.add_argument("--h2h-seeds", type=int, default=40, help="matches per head-to-head pairing (0.7.0 on)")
    sub.add_parser("count", help="list the builds the rules allow and the ones they rule out")
    nw = sub.add_parser("new-week", help="open a week's balance vote record")
    nw.add_argument("week")
    args = ap.parse_args(argv)
    if args.cmd == "count":
        tree = e.Tree.load()
        builds, ruled_out = enumerate_builds(tree)
        for b in builds:
            print(f"{b.id}: {build_name(tree, b)}")
        for r in ruled_out:
            print(f"ruled out {r['id']}: {r['clash'][0]} excludes {r['clash'][1]}")
        print(f"{len(builds)} builds, {len(ruled_out)} ruled out, {len(builds) + len(ruled_out)} pairings")
    elif args.cmd == "simulate":
        out = simulate_all(args.seeds, args.workers, args.h2h_seeds)
        path = Path(args.out) if args.out else RESULTS_DIR / f"{out['rules_version']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, indent=1) + "\n")
        print(f"Wrote {path}")
    else:
        print(f"Wrote {new_week(args.week)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
