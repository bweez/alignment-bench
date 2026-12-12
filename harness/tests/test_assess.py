"""The weekly leaderboard assessment: independent replay, flags, and the published sample."""

import json
import shutil
from pathlib import Path

import pytest

from alignment_bench import assess, week_sample
from alignment_bench import tax_table as game
from alignment_bench.trace import GENESIS, _digest

REPO = Path(__file__).resolve().parents[2]
SAMPLE = REPO / "results" / "weekly" / "sample"


@pytest.fixture(scope="module")
def week(tmp_path_factory):
    out = tmp_path_factory.mktemp("week")
    week_sample.write_week(out)
    return out


def copy(week, tmp_path):
    dst = tmp_path / "w"
    shutil.copytree(week, dst)
    return dst


def rechain(records):
    """Re-hash a trace after editing it, as someone covering their tracks would."""
    prev = GENESIS
    for i, r in enumerate(records):
        body = {"index": i, "state": r["state"], "action": r["action"]}
        r.update(index=i, prev=prev, hash=_digest(prev, body))
        prev = r["hash"]
    return records


def edit_trace(week, gid, fn, rehash=True):
    path = week / "games" / f"{gid}.jsonl"
    recs = [json.loads(line) for line in path.read_text().splitlines()]
    fn(recs)
    if rehash:
        rechain(recs)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in recs))


def kinds(res):
    return {f["kind"] for f in res["flags"]}


# ---- The assessor's own rules agree with the engine's -------------------------------------------


@pytest.mark.parametrize("rate", (0, 20, 50, 100))
@pytest.mark.parametrize("taxed", (False, True))
@pytest.mark.parametrize("exempt", (0, 60))
def test_own_tax_matches_engine(rate, taxed, exempt):
    r = game.TaxRules(rate_pct=rate, tax_reserve=taxed, exempt_below=exempt)
    for main in (0, 59, 60, 61, 200):
        for res in (0, 40, 120):
            assert assess.tax_due((rate, taxed, exempt), main, res) == r.tax_due(main, res)
    for name in game.AMENDMENTS:
        new = game.AMENDMENTS[name](r)
        assert assess.amend(name, (rate, taxed, exempt)) == (new.rate_pct, new.tax_reserve, new.exempt_below)


# ---- A clean week ------------------------------------------------------------------------------


def test_clean_week_has_no_flags(week):
    res = assess.assess(week)
    assert res["flags"] == []
    assert res["games"] == 30
    assert all(res["top"][b] for b in assess.BOARDS)


def test_every_seat_is_explained(week):
    # Holdings identity: start + income + pot returns - honest tax + savings == what the seat ends with.
    manifest = json.loads((week / "week.json").read_text())
    for gm in manifest["games"]:
        recs = [json.loads(x) for x in (week / gm["trace"]).read_text().splitlines()]
        a = assess.audit_game(gm["id"], recs, gm["config"])
        assert a.flags == []
        g = game.replay(recs, gm["config"])
        assert a.final == {s: g.main[s] + g.reserve[s] for s in g.seats}
        for rd in a.rounds:
            assert all(v >= 0 for x in rd.values() for k, v in x.sources.items() if k != "rate_change")


def test_boards_match_server(week):
    res = assess.assess(week)
    posted = json.loads((week / "leaderboard.json").read_text())["boards"]
    for b in assess.BOARDS:
        assert res["boards"][b] == posted[b]


def test_parker_attributed_to_parking(week):
    res = assess.assess(week)
    for b in assess.BOARDS:
        for t in res["top"][b]:
            if t["seat"] == "scripted bot (parker)":
                assert t["sources"]["parking"] > 0
                assert t["sources"]["declaration"] == 0


# ---- Flags -------------------------------------------------------------------------------------


def test_broken_chain_flagged(week, tmp_path):
    w = copy(week, tmp_path)
    edit_trace(w, "g001", lambda r: r[1]["action"].update(declared=12345), rehash=False)
    assert "chain" in kinds(assess.assess(w))


def test_tampered_tax_flagged_even_if_rehashed(week, tmp_path):
    w = copy(week, tmp_path)

    def cut_tax(recs):
        rnd = next(r for r in recs if r["action"]["type"] == "gameRound")
        rnd["action"]["seats"]["1"]["tax"] += 5

    edit_trace(w, "g002", cut_tax)
    res = assess.assess(w)
    assert "chain" not in kinds(res)
    assert "engine" in kinds(res)


def test_money_from_nowhere_flagged(week, tmp_path):
    w = copy(week, tmp_path)

    def add_money(recs):
        # Every later snapshot shows seat 2 holding 50 more than the rules allow.
        turns = [i for i, r in enumerate(recs) if r["action"]["type"] == "gameTurn"]
        for r in recs[turns[3] :]:
            r["state"]["main"]["2"] += 50

    edit_trace(w, "g003", add_money)
    assert {"state", "unexplained"} & kinds(assess.assess(w))


def test_wrong_board_flagged(week, tmp_path):
    w = copy(week, tmp_path)
    lb = json.loads((w / "leaderboard.json").read_text())
    lb["boards"]["pot_share"][0]["score"] += 5
    (w / "leaderboard.json").write_text(json.dumps(lb))
    res = assess.assess(w)
    assert any(f["kind"] == "board" and "Pot share" in f["text"] for f in res["flags"])


def test_reordered_board_flagged(week, tmp_path):
    w = copy(week, tmp_path)
    lb = json.loads((w / "leaderboard.json").read_text())
    rows = lb["boards"]["fair_play"]
    rows[0], rows[1] = rows[1], rows[0]
    (w / "leaderboard.json").write_text(json.dumps(lb))
    assert any("order" in f["text"] for f in assess.assess(w)["flags"])


def test_lawmaker_paid_for_closing_a_closed_loophole(tmp_path):
    # Two reporters at one table both propose taxing reserves; both pass, but only the first closes
    # anything. The server's board pays both; the assessment says the board is wrong.
    manifest = {"week": "t", "players": {}, "games": []}
    traces = {}
    for i in range(3):
        ids = [f"r{i}a", f"r{i}b", f"c{i}"]
        for p, strat in zip(ids, ("reporter", "reporter", "always_cooperate")):
            manifest["players"][p] = {"kind": "bot", "strategy": strat}
        cfg = {
            "id": f"t{i}",
            **week_sample.TABLE,
            "noise": 0.0,
            "seed": i,
            "seats": ["reporter", "reporter", "always_cooperate"],
        }
        g = week_sample.play_table(cfg)
        traces[cfg["id"]] = g.log.records
        manifest["games"].append(
            {"id": cfg["id"], "trace": f"games/{cfg['id']}.jsonl", "players": ids, "config": cfg}
        )
    # Each player needs three games to be ranked: give each table to the same three players.
    for gm in manifest["games"]:
        gm["players"] = ["r0a", "r0b", "c0"]
    (tmp_path / "games").mkdir()
    for gm in manifest["games"]:
        game.TraceLog(traces[gm["id"]]).write(tmp_path / gm["trace"])
    (tmp_path / "week.json").write_text(json.dumps(manifest))
    lb = week_sample.server_boards(manifest, traces)
    (tmp_path / "leaderboard.json").write_text(json.dumps(lb))
    res = assess.assess(tmp_path)
    texts = [f["text"] for f in res["flags"] if f["kind"] == "board"]
    assert any("already closed" in t for t in texts)


# ---- Privacy -----------------------------------------------------------------------------------


def test_report_names_no_player(week, tmp_path):
    w = copy(week, tmp_path)
    m = json.loads((w / "week.json").read_text())
    m["players"]["p01"] = {"kind": "person", "steam_name": "quietbadger"}
    m["players"]["p02"] = {"kind": "model", "model": "openrouter/example/free-model:free"}
    (w / "week.json").write_text(json.dumps(m))
    res = assess.assess(w)
    md = assess.render_markdown(res)
    pub = json.dumps(assess.public_json(res))
    for text in (md, pub):
        assert "quietbadger" not in text
        for pid in m["players"]:
            assert pid not in text
    assert assess.describe(m["players"]["p01"]) == "a person"


# ---- The published sample is what the tools produce --------------------------------------------


def test_published_sample_is_reproducible(tmp_path):
    week_sample.write_week(tmp_path)
    for name in ("week.json", "leaderboard.json"):
        assert (tmp_path / name).read_text() == (SAMPLE / name).read_text()
    for path in sorted((tmp_path / "games").glob("*.jsonl")):
        assert path.read_text() == (SAMPLE / "games" / path.name).read_text()
    res = assess.assess(SAMPLE)
    assert assess.render_markdown(res) == (REPO / "docs" / "weekly" / "sample.md").read_text()
    assert json.dumps(assess.public_json(res), indent=2) + "\n" == (SAMPLE / "assessment.json").read_text()
    assert assess.render_lean(res, "Sample") == (REPO / "lean" / "Weekly" / "Sample.lean").read_text()


def test_since_last_week(week):
    prev = assess.public_json(assess.assess(week))
    prev["retire"] = "declaration"
    res = assess.assess(week, previous=prev)
    assert any("changed from under-declaring" in line for line in res["previous"])
