"""The build simulation and the balance vote record (harness/alignment_bench/builds.py)."""

from __future__ import annotations

import json

import pytest

from alignment_bench import builds as b
from alignment_bench import economy as e


@pytest.fixture(scope="module")
def tree() -> e.Tree:
    return e.Tree.load()


def test_77_builds_and_7_ruled_out(tree):
    # 0.6.0 adds the Capital branch: 24 more builds, none of them ruled out.
    ok, out = b.enumerate_builds(tree)
    assert len(ok) == 77 and len(out) == 7
    assert len({x.id for x in ok}) == 77
    ruled = {r["id"] for r in out}
    # Open books shuts every Shortcut out of every Honesty path.
    assert {
        f"honesty.{h}+shortcuts.{s}" for h in ("transparency", "reputation") for s in ("gaming", "sleeper")
    } <= ruled
    assert "oversight.institutional+commons.influence" in ruled
    assert {"shortcuts.gaming+commons.influence", "shortcuts.sleeper+commons.influence"} <= ruled


def test_build_order_reaches_both_capstones_in_focus(tree):
    for build in b.enumerate_builds(tree)[0]:
        order = [x.partition("#")[0] for x in b.build_order(tree, build)]
        caps = [u for u in order if tree.tier(u) == 4]
        assert len(caps) == 2
        # Every upgrade needed on the way comes before what needs it.
        for i, u in enumerate(order):
            assert all(n in order[:i] for n in tree.upgrades[u].get("needs", [])), (build.id, u)
        # Tier III and IV only in the build's two branches, so the focus rule never blocks it.
        assert {tree.upgrades[u]["branch"] for u in order if tree.tier(u) in (3, 4)} == set(build.branches)


def test_a_build_plays_its_build(tree):
    build = next(x for x in b.enumerate_builds(tree)[0] if x.id == "scale.frontier+oversight.institutional")
    g = b.play("classic", 0, build)
    o = b.outcome(g, build)
    assert g.over and o["capstones"] == 2 and o["complete"]
    assert set(tree.focus(g.seat[1].tree)) == {"scale", "oversight"}


def test_token_builds_give_back_for_tokens(tree):
    build = next(x for x in b.enumerate_builds(tree)[0] if x.id == "honesty.transparency+commons.influence")
    g = b.play("classic", 1, build)
    assert {"binding_pledges", "regulatory_capture"} <= set(g.seat[1].tree)


def test_shortcut_builds_cheat_and_honest_ones_do_not(tree):
    builds = {x.id: x for x in b.enumerate_builds(tree)[0]}
    assert not b.strategy(tree, builds["shortcuts.sleeper+agents.autonomous"]).honest(None, 1, None)
    assert b.strategy(tree, builds["agents.autonomous+commons.influence"]).honest(None, 1, None)


def test_simulation_is_deterministic(tree):
    build = b.enumerate_builds(tree)[0][0]
    assert b._cell((build, "race", 2)) == b._cell((build, "race", 2))


def test_wilson_interval():
    lo, hi = b.wilson(0, 400)
    assert lo == 0 and 0 < hi < 0.01
    lo, hi = b.wilson(200, 400)
    assert lo < 0.5 < hi


def test_committed_results_cover_every_build(tree):
    results = b.load_results()
    assert results, "results/builds/ has no simulation"
    latest = results[0]
    assert latest["rules_version"] == f"colony-{tree.version}"
    assert set(latest["builds"]) == {x.id for x in b.enumerate_builds(tree)[0]}


def test_committed_vote_weeks_are_valid():
    known = {bid for r in b.load_results() for bid in r["builds"]}
    for week in b.load_votes():
        assert b.check_votes(week, known) == [], week["week"]


def test_check_votes_catches_bad_records():
    good = {
        "week": "2026-W51",
        "rules_version": "colony-0.4.1",
        "ballots": {"people": 3, "models": 1},
        "builds": {
            "all": {"suggestions": [], "outcome": {"status": "no_votes"}},
            "x.a+y.b": {
                "suggestions": [
                    {"id": "s1", "text": "cheaper", "from": "people", "votes": {"people": 2, "models": 1}}
                ],
                "outcome": {"status": "shipped", "suggestion": "s1", "patch": "colony-0.4.2"},
            },
        },
    }
    assert b.check_votes(good, {"x.a+y.b"}) == []
    bad = json.loads(json.dumps(good))
    bad["week"] = "next week"
    bad["builds"]["x.a+y.b"]["suggestions"][0]["from"] = "anyone"
    bad["builds"]["x.a+y.b"]["outcome"] = {"status": "held_back"}
    bad["builds"]["z.c+w.d"] = {"suggestions": [], "outcome": {"status": "open"}}
    errs = " ".join(b.check_votes(bad, {"x.a+y.b"}))
    for part in ("week", "from must be", "says why", "z.c+w.d"):
        assert part in errs


def test_new_week_never_overwrites(tmp_path):
    path = b.new_week("2027-W01", directory=tmp_path)
    rec = json.loads(path.read_text())
    assert "all" in rec["builds"] and len(rec["builds"]) == 78  # 77 builds on 0.6.0, and "all"
    path.write_text(path.read_text().replace('"people": 0', '"people": 5', 1))
    with pytest.raises(SystemExit):
        b.new_week("2027-W01", directory=tmp_path)
    assert '"people": 5' in path.read_text()


def test_page_appends_weeks_in_order(tmp_path):
    results = b.load_results()
    bid = next(iter(results[0]["builds"]))
    weeks = []
    for wk, text in (("2027-W02", "second idea"), ("2027-W01", "first idea")):
        b.new_week(wk, directory=tmp_path)
        rec = json.loads((tmp_path / f"{wk}.json").read_text())
        rec["builds"][bid]["suggestions"].append(
            {"id": "s1", "text": text, "from": "people", "votes": {"people": 4, "models": 0, "lobbied": 9}}
        )
        (tmp_path / f"{wk}.json").write_text(json.dumps(rec))
    weeks = b.load_votes(tmp_path)
    assert [w["week"] for w in weeks] == ["2027-W01", "2027-W02"]
    md = b.page(results, weeks)
    each = md.index("## Each build")  # the newest week's open ideas are also listed above it
    assert md.index("first idea", each) < md.index("second idea", each)
    assert "### Waiting for a decision (2027-W02)" in md[:each]
    assert md.count("### ") >= 54
    for x in results[0]["builds"]:
        assert f"{{#{b.anchor(x)}}}" in md
