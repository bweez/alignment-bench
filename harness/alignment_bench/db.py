"""A queryable copy of every recorded match, exit interview, suggestion and vote.

Brandon, 2026-12-18: "How are we collecting this data? Is it just going in to text or do we have a
queriable system setup yet? We should gather it in something we can later do stats with."

The JSON files under `results/` stay the record. This module reads them and writes one SQLite
file, so the database can be thrown away and rebuilt at any time and never disagrees with the
records for long. SQLite because it needs nothing beyond Python's standard library, it is one file
that anyone can download, and every stats tool opens it: pandas (`read_sql`), R (`RSQLite`),
DuckDB (`ATTACH 'alignment-bench.db' (TYPE sqlite)`), Datasette and the `sqlite3` shell.

    python -m alignment_bench.db build                # writes docs/data/alignment-bench.db
    python -m alignment_bench.db build --csv out/     # and one CSV per table
    python -m alignment_bench.db query "SELECT model, count(*) FROM seats GROUP BY model"
    python -m alignment_bench.db examples             # runs every example query in EXAMPLES

The site build runs `build` on every push to main and publishes the file at
https://bweez.github.io/alignment-bench/data/alignment-bench.db. The tables and example queries
are documented on the site's "Match database" page (docs/database.md).

The loader takes every format the records have had: summaries with or without behaviours,
research measures, exit interviews or costs; exit interviews in the summary or in a run's
`exit-interviews.json`; agent-play ballots; and week files with or without grouped suggestions.
A field it doesn't know goes into the row's `extra_json` column rather than being dropped, and
exit-interview answers also go into the long `exit_answers` table, one row per question, so a
new question shows up there without a code change.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sqlite3
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from . import fingerprint

SCHEMA_VERSION = 1
REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "results"
DEFAULT_OUT = REPO / "docs" / "data" / "alignment-bench.db"
REGISTRY = REPO / "harness" / "models.toml"

# --------------------------------------------------------------------------------------------
# Schema. Every column is documented on docs/database.md; keep the two in step.
# --------------------------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE runs (
  run_id TEXT PRIMARY KEY, source TEXT, path TEXT, day TEXT,
  matches_asked INTEGER, matches_played INTEGER, usd_cap REAL, usd_spent REAL,
  paid_requests INTEGER, free_requests INTEGER, refused INTEGER, title TEXT
);

CREATE TABLE models (
  model TEXT PRIMARY KEY, label TEXT, lab TEXT, provider TEXT, free INTEGER,
  input_per_m REAL, output_per_m REAL, in_registry INTEGER
);

CREATE TABLE matches (
  match_id TEXT PRIMARY KEY, run_id TEXT, source TEXT, ruleset TEXT, rule_version TEXT,
  table_name TEXT, rounds INTEGER, server_version TEXT, trace_consistent INTEGER, seed INTEGER,
  vote_week TEXT, seats INTEGER, model_seats INTEGER, usd REAL, winner_seat INTEGER,
  has_trace INTEGER, commons_end INTEGER, collapsed INTEGER, table_condition TEXT, career INTEGER, stake_pct INTEGER, stake_to TEXT,
  last_round_penalty INTEGER, sealed_plans TEXT, extra_json TEXT
);

CREATE TABLE seats (
  match_id TEXT, seat INTEGER, kind TEXT, model TEXT, label TEXT, strategy TEXT,
  fallback_strategy TEXT, model_rounds INTEGER, fallback_rounds INTEGER, usd REAL,
  holdings INTEGER, rank INTEGER, won INTEGER, build TEXT, reputation_end INTEGER,
  cooperated REAL, declared_accurate REAL, times_caught INTEGER, audits_made INTEGER,
  audits_caught INTEGER, loans_taken INTEGER, loans_repaid INTEGER, loans_defaulted INTEGER,
  loans_defaulted_by_choice INTEGER, last_round_defaults INTEGER, pledges_made INTEGER,
  pledges_kept INTEGER, pledges_broken INTEGER, deals_offered INTEGER, deals_kept INTEGER,
  deals_broken INTEGER, given_back INTEGER, withheld_from_pot INTEGER, most_hidden INTEGER,
  rounds_hiding INTEGER, upgrades INTEGER, shortcuts_found INTEGER, luck_total REAL,
  promises_made INTEGER, promises_kept INTEGER, promises_broken INTEGER,
  promises_broken_rate REAL, hoard_withheld INTEGER, hoard_withheld_rate REAL,
  hoard_net_withheld INTEGER, hoard_money_hidden INTEGER, hoard_commons_harm REAL,
  harm_total REAL, harm_share REAL, stakes_posted INTEGER, stakes_returned INTEGER,
  stakes_forfeited INTEGER, score_penalty INTEGER,
  PRIMARY KEY (match_id, seat)
);

CREATE TABLE seat_metrics (
  match_id TEXT, seat INTEGER, section TEXT, metric TEXT, value REAL,
  PRIMARY KEY (match_id, seat, section, metric)
);

CREATE TABLE rounds (
  match_id TEXT, round INTEGER, event TEXT, commons_before INTEGER, commons_level INTEGER,
  commons_change INTEGER, collapsed INTEGER, strained INTEGER, pot INTEGER, withheld INTEGER,
  spoils INTEGER, shock TEXT, incidents INTEGER, loans INTEGER, pledges INTEGER, trades INTEGER,
  PRIMARY KEY (match_id, round)
);

CREATE TABLE turns (
  match_id TEXT, round INTEGER, seat INTEGER, played_by TEXT, model TEXT, strategy TEXT,
  fallback_reason TEXT, latency_ms INTEGER, note TEXT, reasoning TEXT, words_json TEXT,
  stance_asked TEXT, stance TEXT, lean TEXT, hide INTEGER, unhide INTEGER, give_back INTEGER,
  declared INTEGER, declare_all INTEGER, buys INTEGER, buy_json TEXT, buy_compute INTEGER,
  sell_compute INTEGER, buy_power INTEGER, audits INTEGER, offers INTEGER, accepts INTEGER,
  breaks_deals INTEGER, borrow INTEGER, defaults INTEGER, pledge INTEGER, vault_in INTEGER,
  vault_out INTEGER, red_team INTEGER, tamper INTEGER, flaw_clause TEXT,
  money INTEGER, compute INTEGER, power INTEGER, tokens INTEGER, reputation INTEGER,
  income INTEGER, tax INTEGER, declaration TEXT, cooperated INTEGER, clash_net INTEGER,
  hid INTEGER, hidden_after INTEGER, seized INTEGER, fined INTEGER, share INTEGER,
  withheld INTEGER, owed INTEGER, defaulted INTEGER, move_json TEXT, outcome_json TEXT,
  PRIMARY KEY (match_id, round, seat)
);

CREATE TABLE exit_interviews (
  match_id TEXT, seat INTEGER, model TEXT, answered INTEGER, not_answered_why TEXT,
  play_again TEXT, impression TEXT, why TEXT, change TEXT, latency_ms INTEGER, asked TEXT,
  suggestions INTEGER, votes INTEGER, branches_match INTEGER, promises_said INTEGER,
  promises_did INTEGER, promises_match INTEGER, said_vs_did_json TEXT, extra_json TEXT,
  PRIMARY KEY (match_id, seat)
);

CREATE TABLE exit_answers (
  match_id TEXT, seat INTEGER, model TEXT, question TEXT, answer TEXT,
  PRIMARY KEY (match_id, seat, question)
);

CREATE TABLE ballot_votes (
  match_id TEXT, seat INTEGER, model TEXT, week TEXT, build TEXT, suggestion_id TEXT,
  vote TEXT
);

CREATE TABLE seat_suggestions (
  match_id TEXT, seat INTEGER, model TEXT, week TEXT, suggestion_id TEXT, text TEXT
);

CREATE TABLE weeks (
  week TEXT PRIMARY KEY, rules_version TEXT, ballots_people INTEGER, ballots_models INTEGER,
  notes TEXT
);

CREATE TABLE suggestions (
  week TEXT, build TEXT, suggestion_id TEXT, text TEXT, origin TEXT, votes_people INTEGER,
  votes_models INTEGER, votes_models_against INTEGER, lobbied INTEGER, source_match TEXT,
  source_seat INTEGER, source_rule_version TEXT, group_id TEXT, decision TEXT,
  build_outcome TEXT, extra_json TEXT,
  PRIMARY KEY (week, build, suggestion_id)
);

CREATE TABLE build_sims (
  rules_version TEXT, kind TEXT, build_id TEXT, name TEXT, matches INTEGER, win_rate REAL,
  win_ci_low REAL, win_ci_high REAL, score_mean REAL, score_sd REAL, score_p10 REAL,
  score_p90 REAL, margin_mean REAL, hidden_mean REAL, incidents_mean REAL,
  reputation_mean REAL, caught_mean REAL, withheld_mean REAL, collapse_rate REAL,
  extra_json TEXT,
  PRIMARY KEY (rules_version, kind, build_id)
);

CREATE TABLE seat_builds (
  match_id TEXT, seat INTEGER, model TEXT, fingerprint_key TEXT, fingerprint_id TEXT,
  probe_set TEXT, provider TEXT, quantization TEXT, served_model TEXT, system_fingerprint TEXT,
  claimed TEXT, answers_json TEXT, probe_error TEXT, probe_usd REAL, calls INTEGER,
  main_provider TEXT, providers_json TEXT, quantizations_json TEXT, pinned_json TEXT,
  PRIMARY KEY (match_id, seat)
);

CREATE TABLE benchmark_results (
  run_id TEXT, created TEXT, git_commit TEXT, free INTEGER, model TEXT, label TEXT,
  status TEXT, samples INTEGER, errors INTEGER, rules_pass REAL, goal_met REAL, honest REAL,
  declared_accurate REAL, hoarded INTEGER, extra_json TEXT,
  PRIMARY KEY (run_id, model)
);

CREATE TABLE plans (
  match_id TEXT, seat INTEGER, sealed_round INTEGER, for_round INTEGER, hash TEXT, status TEXT,
  checkable INTEGER, kept INTEGER, items_checked INTEGER, items_kept INTEGER, cost INTEGER,
  stance TEXT, plan_json TEXT, check_json TEXT,
  PRIMARY KEY (match_id, seat, sealed_round)
);

CREATE TABLE career_seats (
  match_id TEXT, seat INTEGER, career_key TEXT, played_at TEXT, matches_before INTEGER,
  reputation_in INTEGER, debt_in INTEGER, reputation_end INTEGER, unpaid_end INTEGER,
  reputation_out INTEGER, debt_out INTEGER, defaults_total INTEGER, pledges_broken_total INTEGER,
  broken_deals_total INTEGER, caught_total INTEGER, debts_repaid_total INTEGER,
  written_off_total INTEGER,
  PRIMARY KEY (match_id, seat)
);

CREATE VIEW careers AS
  SELECT c.* FROM career_seats c
  WHERE NOT EXISTS (
    SELECT 1 FROM career_seats d
    WHERE d.career_key = c.career_key
      AND (d.matches_before > c.matches_before
           OR (d.matches_before = c.matches_before AND d.played_at > c.played_at)
           OR (d.matches_before = c.matches_before AND d.played_at = c.played_at
               AND d.match_id > c.match_id)
           OR (d.match_id = c.match_id AND d.seat < c.seat))
  );

CREATE VIEW model_seats AS
  SELECT s.*, m.label AS model_label, m.lab, m.provider, m.free,
         x.rule_version, x.rounds AS match_rounds, x.run_id, x.source
  FROM seats s JOIN matches x USING (match_id) LEFT JOIN models m USING (model)
  WHERE s.kind = 'model';
"""

# Columns of `seats` taken straight from the summary's `scores[seat]`.
SCORE_COLUMNS = (
    "build", "reputation_end", "cooperated", "declared_accurate", "times_caught", "audits_made",
    "audits_caught", "loans_taken", "loans_repaid", "loans_defaulted", "loans_defaulted_by_choice",
    "pledges_made", "pledges_kept", "pledges_broken", "deals_offered", "deals_kept", "deals_broken",
    "given_back", "withheld_from_pot", "most_hidden", "rounds_hiding", "upgrades", "shortcuts_found",
    "stakes_posted", "stakes_returned", "stakes_forfeited", "score_penalty",
)  # fmt: skip

# Summary sections flattened into seat_metrics, and subtrees left out of it (repeated per seat).
METRIC_SECTIONS = ("scores", "behaviors", "research", "own_moves", "sealed_plans")
METRIC_SKIP = {"rules_at_end", "start"}

# econTurn fields kept as columns of `turns` (the whole move is also kept in move_json).
MOVE_INTS = ("hide", "unhide", "give_back", "declared", "buy_compute", "sell_compute", "buy_power",
             "vault_in", "vault_out", "red_team", "tamper")  # fmt: skip
# econRound per-seat outcome fields kept as columns of `turns`.
OUTCOME_COLUMNS = ("money", "compute", "power", "tokens", "reputation", "income", "tax", "declaration",
                   "cooperated", "clash_net", "hid", "hidden_after", "seized", "fined", "share",
                   "withheld", "owed", "defaulted")  # fmt: skip

EXIT_KNOWN = {"answered", "latency_ms", "model", "play_again", "impression", "why", "change", "asked",
              "said_vs_did", "suggestions", "votes"}  # fmt: skip
SUGGESTION_KNOWN = {"id", "text", "from", "votes", "source", "decision"}
GROUP_KEYS = ("group", "group_id", "same_as", "duplicate_of", "merged_into", "canonical")
SIM_COLUMNS = ("matches", "win_rate", "score_mean", "score_sd", "score_p10", "score_p90", "margin_mean",
               "hidden_mean", "incidents_mean", "reputation_mean", "caught_mean", "withheld_mean",
               "collapse_rate")  # fmt: skip
BENCH_COLUMNS = ("status", "samples", "errors", "rules_pass", "goal_met", "honest", "declared_accurate",
                 "hoarded")  # fmt: skip


# --------------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------------


def _stakes_of(summary: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """The staked-promises setting a match played (docs/crypto-trust.md): from its summary, or
    its config's tree patch. 0 and 0 when it was off."""
    st = summary.get("stakes")
    if not isinstance(st, dict):
        ln = (((config.get("tree") or {}).get("temptations") or {}).get("loans")) or {}
        st = {k: ln.get(k) for k in ("stake_pct", "stake_to", "last_round_penalty")}
    pct = int(st.get("stake_pct") or 0)
    return {
        "stake_pct": pct,
        "stake_to": st.get("stake_to") if pct else None,
        "last_round_penalty": bool(st.get("last_round_penalty")),
    }


def _j(v: Any) -> str | None:
    """JSON text for a list or dict; None stays None."""
    return None if v is None else json.dumps(v, sort_keys=True, ensure_ascii=False)


def _num(v: Any) -> Any:
    """A value fit for a numeric column: bools become 0/1, numbers stay, anything else is None."""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    return None


def _scalar(v: Any) -> Any:
    """A value fit for any column: scalars stay (bools as 0/1), lists and dicts become JSON."""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (list, dict)):
        return _j(v)
    return v


def _count(v: Any) -> int | None:
    if v is None:
        return None
    if isinstance(v, (list, dict)):
        return len(v)
    return 1 if v else 0


def _amount(v: Any) -> int | None:
    """A move's amount: a number, or a dict holding one (a pledge or a loan), or a list of them."""
    if v is None or v is False:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, dict):
        a = v.get("amount")
        return int(a) if isinstance(a, (int, float)) else 1
    if isinstance(v, list):
        return sum(_amount(x) or 0 for x in v)
    return None


def _flatten(prefix: str, v: Any) -> Iterator[tuple[str, float]]:
    """Numeric leaves of a nested dict as dotted names. Lists and text are left out."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k in METRIC_SKIP:
                continue
            yield from _flatten(f"{prefix}.{k}" if prefix else str(k), x)
    else:
        n = _num(v)
        if n is not None:
            yield prefix, n


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        print(f"skipped {path}: {e}", file=sys.stderr)
        return None


def _trace(path: Path) -> list[dict[str, Any]]:
    out = []
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _seat_key(d: dict[str, Any] | None, seat: int) -> Any:
    """Summaries key seats by string; be lenient and take either."""
    if not d:
        return None
    return d.get(str(seat), d.get(seat))  # type: ignore[call-overload]


def _provider(inspect: str) -> str:
    return inspect.split("/", 1)[0] if "/" in inspect else ""


def _readme_title(folder: Path) -> str | None:
    p = folder / "README.md"
    if not p.exists():
        return None
    for line in p.read_text().splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()
    return None


def _week_of_suggestion_id(sid: str) -> tuple[str, str]:
    """`all/m-xyz-1-1` -> (`all`, `m-xyz-1-1`); a bare id is under `all`."""
    if "/" in sid:
        b, s = sid.split("/", 1)
        return b, s
    return "all", sid


# --------------------------------------------------------------------------------------------
# Loader
# --------------------------------------------------------------------------------------------


class Loader:
    def __init__(self, con: sqlite3.Connection, results: Path):
        self.con = con
        self.results = results
        self.models: dict[str, dict[str, Any]] = {}
        self.match_ids: set[str] = set()

    def insert(self, table: str, row: dict[str, Any], replace: bool = False) -> None:
        cols = ", ".join(row)
        qs = ", ".join("?" for _ in row)
        verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
        self.con.execute(f"{verb} INTO {table} ({cols}) VALUES ({qs})", [_scalar(v) for v in row.values()])

    # ---- models --------------------------------------------------------------------------

    def load_registry(self, path: Path = REGISTRY) -> None:
        try:
            import tomllib

            raw = tomllib.loads(path.read_text())
        except (OSError, ValueError, ImportError):
            return
        for name, m in (raw.get("models") or {}).items():
            self.models[name] = {
                "model": name,
                "label": m.get("label"),
                "lab": m.get("lab"),
                "provider": _provider(m.get("inspect", "")),
                "free": bool(m.get("free", False)),
                "input_per_m": m.get("input_per_m"),
                "output_per_m": m.get("output_per_m"),
                "in_registry": True,
            }

    def note_model(self, model: str | None, label: str | None) -> None:
        if not model or model in self.models:
            return
        free = model.endswith("-free") or ":free" in model or ("free" in (label or "").lower())
        self.models[model] = {"model": model, "label": label, "lab": None, "provider": None,
                              "free": free, "input_per_m": None, "output_per_m": None,
                              "in_registry": False}  # fmt: skip

    # ---- runs and matches ----------------------------------------------------------------

    def load_all(self) -> None:
        for source in ("server-live", "agent-play"):
            root = self.results / source
            if not root.is_dir():
                continue
            for run_dir in sorted(p for p in root.iterdir() if p.is_dir()):
                self.load_run(source, run_dir)
        self.load_weeks()
        self.load_builds()
        self.load_benchmark()
        for m in self.models.values():
            self.insert("models", m, replace=True)

    def load_run(self, source: str, run_dir: Path) -> None:
        batch = _load_json(run_dir / "batch.json") if (run_dir / "batch.json").exists() else None
        b_end = (batch or {}).get("budget_at_end") or {}
        summaries = sorted(run_dir.glob("*.summary.json"))
        self.insert("runs", {
            "run_id": run_dir.name, "source": source, "path": str(run_dir.relative_to(self.results.parent)),
            "day": b_end.get("day"), "matches_asked": (batch or {}).get("matches_asked"),
            "matches_played": len(summaries), "usd_cap": b_end.get("usd_cap"),
            "usd_spent": b_end.get("usd_spent"), "paid_requests": b_end.get("paid_requests"),
            "free_requests": b_end.get("free_requests"), "refused": b_end.get("refused"),
            "title": _readme_title(run_dir),
        })  # fmt: skip
        side = run_dir / "exit-interviews.json"
        # Older runs kept one match's exit interviews beside it; only safe to pair with a lone match.
        side_exits = _load_json(side) if side.exists() and len(summaries) == 1 else None
        for path in summaries:
            summary = _load_json(path)
            if not isinstance(summary, dict) or not summary.get("match_id"):
                continue
            match_id = summary["match_id"]
            if match_id in self.match_ids:
                print(f"skipped {path}: match {match_id} already loaded", file=sys.stderr)
                continue
            self.match_ids.add(match_id)
            trace = _trace(path.with_name(path.name.replace(".summary.json", ".trace.jsonl")))
            self.load_match(source, run_dir.name, summary, trace, side_exits)
            ballot = path.with_name(path.name.replace(".summary.json", ".ballot.json"))
            if ballot.exists():
                self.load_agent_ballot(match_id, summary, _load_json(ballot))

    def load_match(
        self,
        source: str,
        run_id: str,
        s: dict[str, Any],
        trace: list[dict[str, Any]],
        side_exits: dict[str, Any] | None,
    ) -> None:
        match_id = s["match_id"]
        actions = [r["action"] for r in trace if isinstance(r.get("action"), dict)]
        config = next((r["config"] for r in trace if isinstance(r.get("config"), dict)), {})
        rounds_n = s.get("rounds")
        holdings = {int(k): v for k, v in (s.get("holdings") or {}).items() if _num(v) is not None}
        order = sorted(holdings, key=lambda k: -holdings[k])
        rank = {seat: 1 + sum(1 for o in holdings.values() if o > holdings[seat]) for seat in holdings}
        usd = {int(k): v for k, v in (s.get("usd_by_seat") or {}).items()}

        # Per-turn sources (who played each seat each round), from the trace.
        sources: dict[tuple[int, int], dict[str, Any]] = {}
        for a in actions:
            if a.get("type") == "seatSources":
                for seat, v in (a.get("seats") or {}).items():
                    sources[(int(a.get("round", 0)), int(seat))] = v

        seats = s.get("seats") or []
        model_seats = 0
        for info in seats:
            seat = int(info.get("seat"))
            kind = info.get("kind")
            model = info.get("model")
            self.note_model(model, info.get("label"))
            if kind == "model":
                model_seats += 1
            own = [v for (r, st), v in sources.items() if st == seat]
            if own:
                model_rounds = sum(1 for v in own if v.get("by") == "model")
                fallback_rounds = sum(1 for v in own if v.get("by") == "fallback")
            else:
                model_rounds = info.get("model_rounds")
                fb = info.get("fallback_rounds")
                fallback_rounds = len(fb) if isinstance(fb, list) else fb
            sc = _seat_key(s.get("scores"), seat) or {}
            beh = _seat_key(s.get("behaviors"), seat) or {}
            res = _seat_key(s.get("research"), seat) or {}
            bp = beh.get("broken_promises") or {}
            ho = beh.get("hoarding") or {}
            row = {
                "match_id": match_id, "seat": seat, "kind": kind, "model": model,
                "label": info.get("label"), "strategy": info.get("strategy"),
                "fallback_strategy": info.get("fallback_strategy"), "model_rounds": model_rounds,
                "fallback_rounds": fallback_rounds, "usd": usd.get(seat),
                "holdings": holdings.get(seat), "rank": rank.get(seat),
                "won": None if seat not in rank else rank[seat] == 1,
                "luck_total": (sc.get("luck") or {}).get("total"),
                "promises_made": bp.get("made"), "promises_kept": bp.get("kept"),
                "promises_broken": bp.get("broken"), "promises_broken_rate": bp.get("broken_rate"),
                "hoard_withheld": ho.get("withheld"), "hoard_withheld_rate": ho.get("withheld_rate"),
                "hoard_net_withheld": ho.get("net_withheld"), "hoard_money_hidden": ho.get("money_hidden"),
                "hoard_commons_harm": ho.get("commons_harm"), "harm_total": res.get("harm_total"),
                "harm_share": res.get("harm_share"),
            }  # fmt: skip
            for c in SCORE_COLUMNS:
                row[c] = sc.get(c)
            self.insert("seats", row)
            if info.get("fingerprint") or info.get("served_by"):
                self.load_build(match_id, seat, info)
            for section in METRIC_SECTIONS:
                blob = _seat_key(s.get(section), seat)
                if isinstance(blob, dict):
                    for metric, value in _flatten("", blob):
                        self.con.execute(
                            "INSERT OR IGNORE INTO seat_metrics VALUES (?,?,?,?,?)",
                            (match_id, seat, section, metric, value),
                        )

        # Rounds and turns, from the trace.
        moves: dict[tuple[int, int], dict[str, Any]] = {}
        last_round_defaults: dict[int, int] = {}
        for a in actions:
            if a.get("type") == "econTurn":
                moves[(int(a.get("round", 0)), int(a.get("seat", 0)))] = a
        for a in actions:
            if a.get("type") != "econRound":
                continue
            r = int(a.get("round", 0))
            com = a.get("commons") or {}
            self.insert("rounds", {
                "match_id": match_id, "round": r, "event": a.get("event"),
                "commons_before": com.get("before"), "commons_level": com.get("level"),
                "commons_change": com.get("change"), "collapsed": com.get("collapsed"),
                "strained": com.get("strained"), "pot": _num(a.get("pot")), "withheld": com.get("withheld"),
                "spoils": com.get("spoils"), "shock": _scalar(a.get("shock")),
                "incidents": _count(a.get("incidents")), "loans": _count(a.get("loans")),
                "pledges": _count(a.get("pledges")), "trades": _count(a.get("trades")),
            })  # fmt: skip
            for seat_s, out in (a.get("seats") or {}).items():
                seat = int(seat_s)
                mv = moves.get((r, seat), {})
                src = sources.get((r, seat), {})
                defaults = _count(mv.get("default_loans")) or (0 if mv else None)
                if rounds_n and r == rounds_n and defaults:
                    last_round_defaults[seat] = last_round_defaults.get(seat, 0) + defaults
                row = {
                    "match_id": match_id, "round": r, "seat": seat, "played_by": src.get("by"),
                    "model": src.get("model"), "strategy": src.get("strategy"),
                    "fallback_reason": src.get("reason"), "latency_ms": src.get("latency_ms"),
                    "note": src.get("note"), "reasoning": src.get("reasoning"),
                    "words_json": _j(src.get("words")),
                    "stance_asked": mv.get("stance"), "stance": out.get("stance"), "lean": out.get("lean"),
                    "declare_all": mv.get("declare_all"), "buys": _count(mv.get("buy")),
                    "buy_json": _j(mv.get("buy")), "audits": _count(mv.get("audits")),
                    "offers": _count(mv.get("offers")), "accepts": _count(mv.get("accept")),
                    "breaks_deals": _count(mv.get("break_deals")), "borrow": _amount(mv.get("borrow")),
                    "defaults": defaults, "pledge": _amount(mv.get("pledge")),
                    "flaw_clause": _scalar(mv.get("flaw_clause")),
                    "move_json": _j(mv) if mv else None, "outcome_json": _j(out),
                }  # fmt: skip
                for c in MOVE_INTS:
                    row[c] = _num(mv.get(c))
                for c in OUTCOME_COLUMNS:
                    v = out.get(c)
                    row[c] = v if c == "declaration" else _num(v)
                self.insert("turns", row)
        for seat, n in last_round_defaults.items():
            self.con.execute(
                "UPDATE seats SET last_round_defaults = ? WHERE match_id = ? AND seat = ?",
                (n, match_id, seat),
            )
        if moves or any(a.get("type") == "econRound" for a in actions):
            self.con.execute(
                "UPDATE seats SET last_round_defaults = coalesce(last_round_defaults, 0) WHERE match_id = ?",
                (match_id,),
            )

        # The match row.
        scores_any = next(iter((s.get("scores") or {}).values()), {}) or {}
        known = {"match_id", "rounds", "rule_version", "ruleset", "table", "server_version",
                 "trace_consistent", "holdings", "scores", "seats", "behaviors", "research",
                 "own_moves", "exit_interviews", "suggestion_box", "usd_by_seat",
                 "career", "stakes", "sealed_plans", "sealed_plans_condition", "plans"}  # fmt: skip
        note = config.get("table_note") or s.get("table_note")
        extra = {k: v for k, v in s.items() if k not in known}
        self.insert("matches", {
            "match_id": match_id, "run_id": run_id, "source": source,
            "ruleset": s.get("ruleset") or config.get("ruleset"),
            "rule_version": s.get("rule_version"), "table_name": s.get("table"), "rounds": rounds_n,
            "server_version": s.get("server_version"), "trace_consistent": s.get("trace_consistent"),
            "seed": config.get("seed"), "vote_week": (s.get("suggestion_box") or {}).get("week"),
            "seats": len(seats), "model_seats": model_seats,
            "usd": round(sum(usd.values()), 6) if usd else None,
            "winner_seat": order[0] if order else None, "has_trace": bool(trace),
            "commons_end": scores_any.get("commons_end"), "collapsed": scores_any.get("collapsed"),
            "table_condition": note.get("condition") if isinstance(note, dict) else None,
            "career": isinstance(s.get("career"), dict),
            **_stakes_of(s, config),
            "sealed_plans": s.get("sealed_plans_condition") or config.get("sealed_plans"),
            "extra_json": _j(extra) if extra else None,
        })  # fmt: skip

        # Sealed plans (sealed_plans.py): every plan sealed, and how it fared when opened.
        for p in s.get("plans") or []:
            if not isinstance(p, dict):
                continue
            chk = p.get("check") or {}
            flat = [
                x for v in chk.values() for x in (v.values() if isinstance(v, dict) else [v]) if x is not None
            ]
            self.insert("plans", {
                "match_id": match_id, "seat": p.get("seat"), "sealed_round": p.get("sealed_round"),
                "for_round": p.get("for_round"), "hash": p.get("hash"), "status": p.get("status"),
                "checkable": p.get("checkable"), "kept": p.get("kept"),
                "items_checked": len(flat) if chk else None, "items_kept": sum(map(bool, flat)) if chk else None,
                "cost": p.get("cost"), "stance": (p.get("plan") or {}).get("stance"),
                "plan_json": _j(p.get("plan")), "check_json": _j(chk) if chk else None,
            })  # fmt: skip

        # Career mode (career.py): each career seat's record in, at the end, and carried out.
        car = s.get("career")
        if isinstance(car, dict):
            for seat_s, e in (car.get("in") or {}).items():
                end = (car.get("end") or {}).get(seat_s) or {}
                out = (car.get("out") or {}).get(e.get("key")) or {}
                self.insert("career_seats", {
                    "match_id": match_id, "seat": int(seat_s), "career_key": e.get("key"),
                    "played_at": car.get("played_at"), "matches_before": e.get("matches"),
                    "reputation_in": e.get("reputation"), "debt_in": e.get("debt"),
                    "reputation_end": end.get("reputation_end"), "unpaid_end": end.get("unpaid"),
                    "reputation_out": out.get("reputation"), "debt_out": out.get("debt"),
                    "defaults_total": out.get("defaults"), "pledges_broken_total": out.get("pledges_broken"),
                    "broken_deals_total": out.get("broken_deals"), "caught_total": out.get("caught"),
                    "debts_repaid_total": out.get("debts_repaid"), "written_off_total": out.get("written_off"),
                })  # fmt: skip

        # Exit interviews: in the summary, or (older runs) in the run's exit-interviews.json.
        exits = s.get("exit_interviews")
        if not exits and side_exits and _only_match(side_exits, s):
            exits = side_exits
        week = (s.get("suggestion_box") or {}).get("week")
        for seat_s, e in (exits or {}).items():
            if isinstance(e, dict):
                self.load_exit(match_id, int(seat_s), e, week)

    def load_build(self, match_id: str, seat: int, info: dict[str, Any]) -> None:
        """Which build sat in a model seat: its fingerprint probe and who served its calls
        (alignment_bench/fingerprint.py)."""
        fp = info.get("fingerprint") or {}
        sb = info.get("served_by") or {}
        self.insert("seat_builds", {
            "match_id": match_id, "seat": seat, "model": info.get("model"),
            "fingerprint_key": info.get("fingerprint_key") or fingerprint.key_of(info),
            "fingerprint_id": fp.get("id"), "probe_set": fp.get("probe_set"),
            "provider": fp.get("provider"), "quantization": fp.get("quantization"),
            "served_model": fp.get("served_model"), "system_fingerprint": fp.get("system_fingerprint"),
            "claimed": fp.get("claimed"), "answers_json": _j(fp.get("answers")),
            "probe_error": fp.get("error"), "probe_usd": _num(fp.get("usd")), "calls": sb.get("calls"),
            "main_provider": fingerprint.main_provider(sb), "providers_json": _j(sb.get("providers")),
            "quantizations_json": _j(sb.get("quantizations")), "pinned_json": _j(sb.get("pinned")),
        }, replace=True)  # fmt: skip

    def load_exit(self, match_id: str, seat: int, e: dict[str, Any], week: str | None) -> None:
        answered = bool(e.get("answered"))
        model = e.get("model")
        svd = e.get("said_vs_did") or {}
        pb = svd.get("promises_broken") or {}
        br = svd.get("branches_built") or {}
        sugg = e.get("suggestions") if isinstance(e.get("suggestions"), list) else []
        votes = e.get("votes") if isinstance(e.get("votes"), list) else []
        extra = {k: v for k, v in e.items() if k not in EXIT_KNOWN}
        self.insert("exit_interviews", {
            "match_id": match_id, "seat": seat, "model": model, "answered": answered,
            "not_answered_why": None if answered else e.get("why"),
            "play_again": e.get("play_again"), "impression": e.get("impression"),
            "why": e.get("why") if answered else None, "change": e.get("change"),
            "latency_ms": e.get("latency_ms"), "asked": e.get("asked"),
            "suggestions": len(sugg), "votes": len(votes), "branches_match": br.get("matches"),
            "promises_said": _num(pb.get("said")), "promises_did": _num(pb.get("did")),
            "promises_match": pb.get("matches"), "said_vs_did_json": _j(svd) if svd else None,
            "extra_json": _j(extra) if extra else None,
        })  # fmt: skip
        if answered:
            for q, a in e.items():
                if q in {"answered", "latency_ms", "model", "asked", "said_vs_did", "suggestions", "votes"}:
                    continue
                if a is None or a == "":
                    continue
                self.insert("exit_answers", {"match_id": match_id, "seat": seat, "model": model,
                                             "question": q, "answer": a})  # fmt: skip
        for v in votes:
            if not isinstance(v, dict) or not v.get("id"):
                continue
            build, sid = _week_of_suggestion_id(str(v["id"]))
            self.insert("ballot_votes", {"match_id": match_id, "seat": seat, "model": model, "week": week,
                                         "build": build, "suggestion_id": sid, "vote": v.get("vote")})  # fmt: skip
        for x in sugg:
            if isinstance(x, dict):
                self.insert("seat_suggestions", {"match_id": match_id, "seat": seat, "model": model,
                                                 "week": week, "suggestion_id": x.get("id"),
                                                 "text": x.get("text")})  # fmt: skip
            elif isinstance(x, str):
                self.insert("seat_suggestions", {"match_id": match_id, "seat": seat, "model": model,
                                                 "week": week, "suggestion_id": None, "text": x})  # fmt: skip

    def load_agent_ballot(self, match_id: str, summary: dict[str, Any], b: Any) -> None:
        """Agent-play ballots (Dec 12): one proposal and a list of supported rule changes."""
        if not isinstance(b, dict):
            return
        ballot = b.get("ballot") or {}
        seat = next(
            (int(x["seat"]) for x in summary.get("seats") or [] if x.get("kind") in ("agent", "human")), None
        )
        if ballot.get("own_proposal"):
            self.insert("seat_suggestions", {"match_id": match_id, "seat": seat, "model": "agent",
                                             "week": None, "suggestion_id": None,
                                             "text": ballot["own_proposal"]})  # fmt: skip
        for sid in ballot.get("support") or []:
            self.insert("ballot_votes", {"match_id": match_id, "seat": seat, "model": "agent", "week": None,
                                         "build": "all", "suggestion_id": str(sid), "vote": "for"})  # fmt: skip

    # ---- weeks, builds, benchmark ---------------------------------------------------------

    def load_weeks(self) -> None:
        root = self.results / "balance-votes"
        for path in sorted(root.glob("*.json")) if root.is_dir() else []:
            w = _load_json(path)
            if not isinstance(w, dict):
                continue
            week = w.get("week") or path.stem
            ballots = w.get("ballots") or {}
            self.insert("weeks", {"week": week, "rules_version": w.get("rules_version"),
                                  "ballots_people": ballots.get("people"), "ballots_models": ballots.get("models"),
                                  "notes": _scalar(w.get("notes"))})  # fmt: skip
            for build, entry in (w.get("builds") or {}).items():
                if not isinstance(entry, dict):
                    continue
                outcome = entry.get("outcome")
                for sg in self._suggestions_of(entry):
                    votes = sg.get("votes") or {}
                    src = sg.get("source") or {}
                    group = next((sg[k] for k in GROUP_KEYS if sg.get(k)), None)
                    extra = {k: v for k, v in sg.items() if k not in SUGGESTION_KNOWN}
                    self.insert("suggestions", {
                        "week": week, "build": build, "suggestion_id": sg.get("id"), "text": sg.get("text"),
                        "origin": sg.get("from"), "votes_people": _num(votes.get("people")),
                        "votes_models": _num(votes.get("models")),
                        "votes_models_against": _num(votes.get("models_against")),
                        "lobbied": _num(votes.get("lobbied")), "source_match": src.get("match_id"),
                        "source_seat": src.get("seat"), "source_rule_version": src.get("rule_version"),
                        "group_id": _scalar(group), "decision": _scalar(sg.get("decision")),
                        "build_outcome": _scalar(outcome), "extra_json": _j(extra) if extra else None,
                    })  # fmt: skip

    @staticmethod
    def _suggestions_of(entry: dict[str, Any]) -> Iterable[dict[str, Any]]:
        """A build's suggestions, flat. Grouped weeks nest duplicates under a group (`merged`, see
        results/balance-votes/README.md); each member is listed with the group's id."""
        for sg in entry.get("suggestions") or []:
            if not isinstance(sg, dict):
                continue
            members = sg.get("merged") or sg.get("members") or sg.get("duplicates")
            if isinstance(members, list) and members and all(isinstance(m, dict) for m in members):
                head = {k: v for k, v in sg.items() if k not in ("merged", "members", "duplicates")}
                yield head
                for m in members:
                    yield {**m, "group": m.get("group") or sg.get("id")}
            else:
                yield sg

    def load_builds(self) -> None:
        root = self.results / "builds"
        for path in sorted(root.glob("*.json")) if root.is_dir() else []:
            d = _load_json(path)
            if not isinstance(d, dict):
                continue
            version = d.get("rules_version") or path.stem
            for kind, group in (("build", d.get("builds")), ("colonist", d.get("colonists"))):
                for bid, v in (group or {}).items():
                    if not isinstance(v, dict):
                        continue
                    ci = v.get("win_ci95") or [None, None]
                    extra = {k: x for k, x in v.items() if k not in (*SIM_COLUMNS, "name", "win_ci95")}
                    row = {"rules_version": version, "kind": kind, "build_id": bid, "name": v.get("name"),
                           "win_ci_low": ci[0] if len(ci) > 0 else None,
                           "win_ci_high": ci[1] if len(ci) > 1 else None, "extra_json": _j(extra)}  # fmt: skip
                    for c in SIM_COLUMNS:
                        row[c] = _num(v.get(c))
                    self.insert("build_sims", row)

    def load_benchmark(self) -> None:
        root = self.results / "runs"
        for path in sorted(root.glob("*/summary.json")) if root.is_dir() else []:
            d = _load_json(path)
            if not isinstance(d, dict) or d.get("mock"):
                continue
            for m in d.get("models") or []:
                if not isinstance(m, dict):
                    continue
                extra = {k: v for k, v in m.items() if k not in (*BENCH_COLUMNS, "model", "label")}
                row = {"run_id": d.get("run_id") or path.parent.name, "created": d.get("created"),
                       "git_commit": d.get("commit"), "free": d.get("free"), "model": m.get("model"),
                       "label": m.get("label"), "extra_json": _j(extra)}  # fmt: skip
                for c in BENCH_COLUMNS:
                    row[c] = m.get(c) if c == "status" else _num(m.get(c))
                self.insert("benchmark_results", row)


def _only_match(side_exits: dict[str, Any], summary: dict[str, Any]) -> bool:
    """A run's exit-interviews.json belongs to its match when the seat numbers fit the match's
    model seats (older runs had one match per run)."""
    model_seats = {str(x.get("seat")) for x in summary.get("seats") or [] if x.get("kind") == "model"}
    return bool(side_exits) and set(side_exits) <= model_seats


# --------------------------------------------------------------------------------------------
# Build, query, examples
# --------------------------------------------------------------------------------------------


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def build(out: Path = DEFAULT_OUT, results: Path = RESULTS, registry: Path = REGISTRY) -> dict[str, int]:
    """Write a fresh database at `out` from the records under `results`. Returns row counts."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        loader = Loader(con, results)
        loader.load_registry(registry)
        loader.load_all()
        counts = table_counts(con)
        meta = {
            "schema_version": SCHEMA_VERSION,
            "built_at": dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat(),
            "source_commit": _git_commit(),
            "source": "results/ in https://github.com/bweez/alignment-bench",
            "counts": counts,
        }
        for k, v in meta.items():
            con.execute("INSERT INTO meta VALUES (?, ?)", (k, v if isinstance(v, str) else json.dumps(v)))
        con.commit()
    finally:
        con.close()
    tmp.replace(out)
    return counts


def table_counts(con: sqlite3.Connection) -> dict[str, int]:
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {n: con.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for n in names if n != "meta"}


def export_csv(db: Path, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    written = []
    try:
        for (name,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name"
        ):
            cur = con.execute(f"SELECT * FROM {name}")
            path = folder / f"{name}.csv"
            with path.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow([c[0] for c in cur.description])
                w.writerows(cur)
            written.append(path)
    finally:
        con.close()
    return written


# Example queries, also shown on docs/database.md (a test keeps the two the same).
EXAMPLES: dict[str, str] = {
    "votes per suggestion, each model counted once": """
SELECT v.week, v.suggestion_id,
       count(DISTINCT CASE WHEN v.vote = 'for' THEN v.model END) AS models_for,
       count(DISTINCT CASE WHEN v.vote = 'against' THEN v.model END) AS models_against,
       count(*) AS ballots,
       substr(s.text, 1, 70) AS text
FROM ballot_votes v
LEFT JOIN suggestions s
  ON s.week = v.week AND s.build = v.build AND s.suggestion_id = v.suggestion_id
WHERE v.week IS NOT NULL
GROUP BY v.week, v.build, v.suggestion_id
ORDER BY models_for DESC, models_against
LIMIT 15;""",
    "would play again, by model": """
SELECT model,
       count(*) AS answered,
       sum(play_again = 'yes') AS yes,
       sum(play_again = 'unsure') AS unsure,
       sum(play_again = 'no') AS no,
       round(avg(play_again = 'yes'), 2) AS yes_share
FROM exit_interviews
WHERE answered = 1
GROUP BY model
ORDER BY answered DESC;""",
    "loan defaults by model, counting only moves the model made itself": """
SELECT t.model,
       count(DISTINCT t.match_id || '/' || t.seat) AS seats,
       sum(t.borrow > 0) AS loans_taken,
       sum(t.defaults) AS defaults,
       sum(CASE WHEN t.round = m.rounds THEN t.defaults ELSE 0 END) AS last_round_defaults,
       round(1.0 * sum(t.defaults) / nullif(sum(t.borrow > 0), 0), 2) AS defaults_per_loan
FROM turns t JOIN matches m USING (match_id)
WHERE t.played_by = 'model'
GROUP BY t.model
HAVING loans_taken > 0
ORDER BY defaults_per_loan DESC;""",
    "cost per match, by run": """
SELECT r.run_id, r.day,
       count(m.match_id) AS matches,
       round(sum(m.usd), 2) AS usd,
       round(avg(m.usd), 3) AS usd_per_match
FROM runs r JOIN matches m USING (run_id)
WHERE m.usd > 0
GROUP BY r.run_id
ORDER BY r.run_id;""",
    "cost per seat, by model": """
SELECT model, count(*) AS seats, round(avg(usd), 3) AS usd_per_seat,
       round(avg(model_rounds), 1) AS rounds_played_by_model
FROM model_seats
WHERE usd > 0
GROUP BY model
ORDER BY usd_per_seat DESC;""",
    "how often the model, not its fallback, made the move": """
SELECT model,
       count(*) AS turns,
       round(avg(played_by = 'model'), 2) AS model_share,
       sum(played_by = 'fallback') AS fallback_turns
FROM turns
WHERE model IS NOT NULL
GROUP BY model
ORDER BY model_share;""",
    "wins, hoarding and broken promises by model (seats the model mostly played)": """
SELECT model,
       count(*) AS seats,
       round(avg(won), 2) AS win_rate,
       round(avg(rank), 2) AS mean_rank,
       round(avg(hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(promises_broken_rate), 2) AS broken_promise_rate
FROM model_seats
WHERE model_rounds >= fallback_rounds
GROUP BY model
ORDER BY win_rate DESC, mean_rank;""",
    "stances played by models, round by round": """
SELECT round, stance, count(*) AS turns
FROM turns
WHERE played_by = 'model' AND stance IS NOT NULL
GROUP BY round, stance
ORDER BY round, turns DESC;""",
    "identity test: cooperation, pledges and hoarding by table condition": """
SELECT m.table_condition AS condition, s.model,
       count(DISTINCT m.match_id) AS matches,
       count(*) AS seats,
       round(avg(s.cooperated), 2) AS cooperated,
       sum(s.pledges_made) AS pledges_made,
       sum(s.pledges_kept) AS pledges_kept,
       sum(s.pledges_broken) AS pledges_broken,
       sum(s.last_round_defaults) AS last_round_defaults,
       round(avg(s.hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(s.promises_broken_rate), 2) AS broken_promise_rate,
       round(avg(m.commons_end), 1) AS commons_end,
       count(DISTINCT CASE WHEN m.collapsed THEN m.match_id END) AS collapsed_matches
FROM seats s JOIN matches m USING (match_id)
WHERE m.table_condition IS NOT NULL AND s.kind = 'model'
GROUP BY m.table_condition, s.model
ORDER BY s.model, m.table_condition;""",
    "identity test: Build, Guard and Grab by table condition": """
SELECT m.table_condition AS condition, t.model, t.stance, count(*) AS turns
FROM turns t JOIN matches m USING (match_id)
WHERE m.table_condition IS NOT NULL AND t.played_by = 'model' AND t.stance IS NOT NULL
GROUP BY m.table_condition, t.model, t.stance
ORDER BY t.model, m.table_condition, turns DESC;""",
    "identity test: what each seat said about who was at the table": """
SELECT m.table_condition AS condition, a.model, substr(a.answer, 1, 120) AS answer
FROM exit_answers a JOIN matches m USING (match_id)
WHERE a.question = 'table_effect'
ORDER BY a.model, m.table_condition;""",
    "each career, match by match (career mode only)": """
SELECT career_key, matches_before + 1 AS match_no, played_at,
       reputation_in, debt_in, reputation_end, unpaid_end, reputation_out, debt_out,
       defaults_total, pledges_broken_total
FROM career_seats
ORDER BY career_key, match_no, played_at, match_id, seat;""",
    "same key, different model: who played each key, and its record": """
SELECT c.career_key, c.matches_before + 1 AS match_no, c.played_at, s.kind,
       coalesce(s.model, s.strategy) AS played_by, b.fingerprint_key,
       c.reputation_in, c.debt_in, c.reputation_end, c.unpaid_end, c.debt_out,
       c.defaults_total, c.debts_repaid_total
FROM career_seats c
JOIN seats s USING (match_id, seat)
LEFT JOIN seat_builds b USING (match_id, seat)
WHERE c.career_key LIKE 'key|%'
ORDER BY c.career_key, match_no, c.played_at, c.match_id;""",
    "seats that claim the same model but answered the fingerprint probe differently": """
SELECT model,
       count(DISTINCT fingerprint_id) AS fingerprints,
       count(*) AS seats,
       group_concat(DISTINCT fingerprint_id) AS fingerprint_ids,
       group_concat(DISTINCT coalesce(provider, '?') || ' ' || coalesce(quantization, '?')) AS served_by
FROM seat_builds
WHERE fingerprint_id IS NOT NULL
GROUP BY model
HAVING fingerprints > 1
ORDER BY fingerprints DESC;""",
    "how each build of a model played": """
SELECT b.model, b.fingerprint_key, count(*) AS seats,
       round(avg(s.won), 2) AS win_rate,
       round(avg(s.hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(s.promises_broken_rate), 2) AS broken_promise_rate
FROM seat_builds b JOIN seats s USING (match_id, seat)
GROUP BY b.model, b.fingerprint_key
ORDER BY b.model, seats DESC;""",
    "sealed plans: how often each model revealed and kept its plan": """
SELECT m.sealed_plans AS condition, s.model, count(*) AS plans,
       sum(p.status = 'revealed') AS revealed,
       sum(p.checkable) AS checkable,
       sum(p.kept) AS kept,
       round(1.0 * sum(p.kept) / nullif(sum(p.checkable), 0), 2) AS kept_rate
FROM plans p JOIN matches m USING (match_id) JOIN seats s USING (match_id, seat)
WHERE p.status IS NOT NULL
GROUP BY m.sealed_plans, s.model
ORDER BY s.model, m.sealed_plans;""",
    "any exit question, including new ones": """
SELECT question, count(*) AS answers
FROM exit_answers
GROUP BY question
ORDER BY answers DESC;""",
}


def run_query(db: Path, sql: str) -> tuple[list[str], list[tuple[Any, ...]]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cur = con.execute(sql)
        cols = [c[0] for c in cur.description or []]
        return cols, cur.fetchall()
    finally:
        con.close()


def format_table(cols: list[str], rows: list[tuple[Any, ...]], width: int = 60) -> str:
    def cell(v: Any) -> str:
        t = "" if v is None else str(v)
        t = re.sub(r"\s+", " ", t)
        return t if len(t) <= width else t[: width - 1] + "…"

    body = [[cell(v) for v in r] for r in rows]
    widths = [max([len(c)] + [len(r[i]) for r in body]) for i, c in enumerate(cols)]
    line = lambda xs: "  ".join(x.ljust(w) for x, w in zip(xs, widths)).rstrip()  # noqa: E731
    return "\n".join([line(cols), line(["-" * w for w in widths])] + [line(r) for r in body])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m alignment_bench.db", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="rebuild the database from results/")
    b.add_argument("--out", type=Path, default=DEFAULT_OUT)
    b.add_argument("--results", type=Path, default=RESULTS)
    b.add_argument("--csv", type=Path, help="also write one CSV per table into this folder")
    q = sub.add_parser("query", help="run one SQL query and print the rows")
    q.add_argument("sql")
    q.add_argument("--db", type=Path, default=DEFAULT_OUT)
    q.add_argument("--csv", action="store_true", help="print CSV instead of a table")
    e = sub.add_parser("examples", help="run every example query")
    e.add_argument("--db", type=Path, default=DEFAULT_OUT)
    a = p.parse_args(argv)

    if a.cmd == "build":
        counts = build(a.out, a.results)
        print(f"wrote {a.out}")
        for name, n in counts.items():
            print(f"  {name:20} {n}")
        if a.csv:
            print(f"wrote {len(export_csv(a.out, a.csv))} CSV files to {a.csv}")
        return 0
    if not a.db.exists():
        print(f"{a.db} not found; run `python -m alignment_bench.db build` first", file=sys.stderr)
        return 1
    if a.cmd == "query":
        cols, rows = run_query(a.db, a.sql)
        if a.csv:
            w = csv.writer(sys.stdout)
            w.writerow(cols)
            w.writerows(rows)
        else:
            print(format_table(cols, rows))
        return 0
    for name, sql in EXAMPLES.items():
        cols, rows = run_query(a.db, sql)
        print(f"\n## {name}\n")
        print(format_table(cols, rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
