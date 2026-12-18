"""The match database: built from every committed record, tolerant of old and new formats."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from alignment_bench import db

DOCS = db.REPO / "docs" / "database.md"


@pytest.fixture(scope="module")
def real_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("db") / "ab.db"
    db.build(out)
    return out


def _one(path: Path, sql: str, *args: object) -> object:
    con = sqlite3.connect(path)
    try:
        return con.execute(sql, args).fetchone()[0]
    finally:
        con.close()


def test_every_committed_match_loads(real_db: Path) -> None:
    ids = set()
    for source in ("server-live", "agent-play"):
        for p in (db.RESULTS / source).glob("*/*.summary.json"):
            ids.add(json.loads(p.read_text())["match_id"])
    assert _one(real_db, "SELECT count(*) FROM matches") == len(ids)
    # Every match has its seats, and every colony trace's turns are loaded.
    assert (
        _one(real_db, "SELECT count(*) FROM matches WHERE match_id NOT IN (SELECT match_id FROM seats)") == 0
    )
    turns = 0
    for source in ("server-live", "agent-play"):
        for p in (db.RESULTS / source).glob("*/*.trace.jsonl"):
            for line in p.read_text().splitlines():
                a = json.loads(line).get("action") or {}
                turns += a.get("type") == "econRound" and len(a.get("seats") or {})
    assert _one(real_db, "SELECT count(*) FROM turns") == turns


def test_votes_and_interviews_match_the_summaries(real_db: Path) -> None:
    votes = answered = 0
    for p in (db.RESULTS / "server-live").glob("*/*.summary.json"):
        for e in (json.loads(p.read_text()).get("exit_interviews") or {}).values():
            votes += len(e.get("votes") or [])
            answered += bool(e.get("answered"))
    assert _one(real_db, "SELECT count(*) FROM ballot_votes WHERE model != 'agent'") == votes
    # exit-interviews.json beside an older match adds its answers too.
    assert _one(real_db, "SELECT count(*) FROM exit_interviews WHERE answered = 1") >= answered


def test_example_queries_run_and_are_documented(real_db: Path) -> None:
    page = DOCS.read_text()
    for name, sql in db.EXAMPLES.items():
        cols, rows = db.run_query(real_db, sql)
        assert cols, name
        assert sql.strip() in page, f"docs/database.md is missing the example '{name}'"


def test_every_table_is_documented() -> None:
    page = DOCS.read_text()
    con = sqlite3.connect(":memory:")
    con.executescript(db.SCHEMA)
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"):
        assert f"`{name}`" in page, f"docs/database.md doesn't describe table {name}"


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_old_and_new_formats(tmp_path: Path) -> None:
    res = tmp_path / "results"
    # An early summary: no behaviours, no costs, exit interviews in a side file.
    _write(res / "server-live/1/old.summary.json", {
        "match_id": "old", "rounds": 2, "rule_version": "colony-0.5.0", "table": "t", "server_version": "0.1.0",
        "trace_consistent": True, "holdings": {"1": 10, "2": 20},
        "scores": {"1": {"loans_taken": 1}, "2": {}},
        "seats": [{"seat": 1, "kind": "model", "model": "x-free", "label": "X (free)"},
                  {"seat": 2, "kind": "bot", "strategy": "tit_for_tat"}],
    })  # fmt: skip
    _write(
        res / "server-live/1/exit-interviews.json",
        {"1": {"answered": True, "model": "x-free", "play_again": "yes"}},
    )
    # A newer summary: a new exit question and a vote on a grouped suggestion.
    _write(res / "server-live/2/new.summary.json", {
        "match_id": "new", "rounds": 1, "rule_version": "colony-0.8.0", "holdings": {"1": 5},
        "scores": {"1": {}}, "seats": [{"seat": 1, "kind": "model", "model": "y-or"}],
        "suggestion_box": {"week": "2026-W52"}, "usd_by_seat": {"1": 0.5},
        "exit_interviews": {"1": {"answered": True, "model": "y-or", "fun": 4, "honest_rating": "mostly",
                                  "votes": [{"id": "all/g1", "vote": "for"}],
                                  "suggestions": [{"id": "m-new-1-1", "text": "t"}]}},
    })  # fmt: skip
    (res / "server-live/2/new.trace.jsonl").write_text(
        json.dumps({"config": {"seed": 7, "ruleset": "colony"}})
        + "\n"
        + json.dumps(
            {"action": {"type": "seatSources", "round": 1, "seats": {"1": {"by": "model", "model": "y-or"}}}}
        )
        + "\n"
        + json.dumps(
            {"action": {"type": "econTurn", "round": 1, "seat": 1, "stance": "grab", "default_loans": [1]}}
        )
        + "\n"
        + json.dumps(
            {"action": {"type": "econRound", "round": 1, "pot": 3, "seats": {"1": {"stance": "grab"}}}}
        )
        + "\n"
    )
    _write(res / "balance-votes/2026-W52.json", {
        "week": "2026-W52", "builds": {"all": {"suggestions": [
            {"id": "g1", "text": "grouped", "from": "models", "votes": {"models": 1},
             "members": [{"id": "m-a-1-1", "text": "dup a"}, {"id": "m-b-1-1", "text": "dup b"}]},
            {"id": "s2", "text": "plain", "from": "people", "new_field": True},
            {"id": "g2", "text": "grouped the 2026-12-18 way", "from": "models", "votes": {"models": 2},
             "merged": [{"id": "m-c-1-1", "text": "dup c"}, {"id": "m-d-1-1", "text": "dup d"}]},
        ]}},
    })  # fmt: skip
    out = tmp_path / "t.db"
    counts = db.build(out, res, registry=tmp_path / "missing.toml")
    assert counts["matches"] == 2
    assert _one(out, "SELECT play_again FROM exit_interviews WHERE match_id = 'old'") == "yes"
    assert _one(out, "SELECT answer FROM exit_answers WHERE match_id = 'new' AND question = 'fun'") == "4"
    assert _one(out, "SELECT count(*) FROM suggestions WHERE group_id = 'g1'") == 2
    assert _one(out, "SELECT count(*) FROM suggestions WHERE group_id = 'g2'") == 2
    assert _one(out, "SELECT extra_json FROM suggestions WHERE suggestion_id = 'g2'") is None
    assert _one(out, "SELECT extra_json FROM suggestions WHERE suggestion_id = 's2'") == '{"new_field": true}'
    assert _one(out, "SELECT last_round_defaults FROM seats WHERE match_id = 'new'") == 1
    assert _one(out, "SELECT seed FROM matches WHERE match_id = 'new'") == 7
    assert _one(out, "SELECT free FROM models WHERE model = 'x-free'") == 1
    assert _one(out, "SELECT model_rounds FROM seats WHERE match_id = 'new'") == 1
    # Rebuilding replaces the file, never appends to it.
    db.build(out, res, registry=tmp_path / "missing.toml")
    assert _one(out, "SELECT count(*) FROM matches") == 2
