"""Model seats' balance suggestions and votes (suggestions.py). The whole loop, from a batch of
matches to the week's vote record, is in test_server.py."""

import datetime as dt
import json

from alignment_bench import builds, suggestions

SHOWN = [
    {"key": "all/s1", "text": "a", "from": "people"},
    {"key": "all/m-x-1-1", "text": "b", "from": "models"},
]


def test_iso_week_is_utc():
    assert suggestions.iso_week(dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc)) == "2026-W51"
    assert suggestions.iso_week(dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc)) == "2026-W53"


def test_read_answers_keeps_two_suggestions_and_one_vote_per_shown_suggestion():
    args = {
        "suggestions": [{"text": "  Fewer   audits "}, {"text": ""}, "Cheaper vaults", {"text": "a third"}],
        "votes": [
            {"id": "all/s1", "vote": "FOR"},
            {"id": "all/s1", "vote": "against"},  # a second vote on the same one is dropped
            {"id": "all/m-x-1-1", "vote": "maybe"},
            {"id": "all/unknown", "vote": "for"},
            "for",
        ],
    }
    sugs, votes = suggestions.read_answers(args, SHOWN, "abc", 3)
    assert [s["id"] for s in sugs] == ["m-abc-3-1", "m-abc-3-2"]
    assert [s["text"] for s in sugs] == ["Fewer audits", "Cheaper vaults"]
    assert votes == [{"id": "all/s1", "vote": "for"}]
    assert suggestions.read_answers({"suggestions": "x", "votes": None}, SHOWN, "abc", 3) == ([], [])
    long = suggestions.read_answers({"suggestions": [{"text": "x" * 999}]}, [], "abc", 1)[0]
    assert len(long[0]["text"]) == suggestions.TEXT_MAX


def test_the_tool_only_offers_votes_on_what_the_seat_was_shown():
    fields = suggestions.tool_fields(SHOWN)
    assert fields["suggestions"]["maxItems"] == 2
    assert fields["votes"]["items"]["properties"]["id"]["enum"] == ["all/s1", "all/m-x-1-1"]
    assert "votes" not in suggestions.tool_fields([])
    assert "no open suggestions" in suggestions.ask("2026-W51", [])


def test_the_box_leaves_out_decided_suggestions_and_builds_already_weighed(tmp_path):
    week = "2026-W51"
    builds.new_week(week, tmp_path)
    rec = json.loads((tmp_path / f"{week}.json").read_text())
    bid = next(b for b in rec["builds"] if b != "all")
    rec["builds"]["all"]["suggestions"] = [
        {"id": "s1", "text": "open", "from": "people"},
        {"id": "s2", "text": "vetoed", "from": "people", "decision": {"status": "veto", "reason": "soon"}},
    ]
    rec["builds"][bid] = {
        "suggestions": [{"id": "s1", "text": "shipped already", "from": "people"}],
        "outcome": {"status": "shipped", "suggestion": "s1", "patch": "colony-0.7.1"},
    }
    (tmp_path / f"{week}.json").write_text(json.dumps(rec))
    assert builds.check_votes(rec) == []
    box = suggestions.SuggestionBox(week, tmp_path, tmp_path / "none")
    assert [s["key"] for s in box.open()] == ["all/s1"]
    answer = {"suggestions": [{"id": "m-m1-1-1", "text": "new"}], "votes": [{"id": "all/s1", "vote": "for"}]}
    box.record("m1", {1: answer})
    # The least-voted first, so a new suggestion is shown before one already voted on.
    assert [s["key"] for s in box.shown()] == ["all/m-m1-1-1", "all/s1"]
    assert box.shown(limit=1)[0]["votes"] == {"for": 0, "against": 0}


def test_a_veto_says_why_and_a_decision_is_one_of_two():
    rec = json.loads(next(builds.VOTES_DIR.glob("*.json")).read_text())
    veto = {"id": "s1", "text": "x", "from": "models", "decision": {"status": "veto"}}
    rec["builds"]["all"]["suggestions"] = [veto]
    assert builds.check_votes(rec) == ["all/s1: a veto says why"]
    rec["builds"]["all"]["suggestions"][0]["decision"] = {"status": "maybe"}
    assert "decision.status must be one of implement, veto" in builds.check_votes(rec)[0]
    rec["builds"]["all"]["suggestions"][0]["votes"] = {"models_against": -1}
    assert any("models_against" in e for e in builds.check_votes(rec))


def test_gather_opens_a_week_with_no_record_and_adds_nothing_without_matches(tmp_path):
    got = suggestions.gather("2026-W52", tmp_path, tmp_path / "none")
    assert got["opened"] and got["matches"] == 0 and got["new_suggestions"] == 0
    rec = json.loads((tmp_path / "2026-W52.json").read_text())
    assert rec["builds"]["all"]["suggestions"] == [] and builds.check_votes(rec) == []


def test_the_builds_page_lists_what_waits_for_a_decision():
    week = {
        "week": "2026-W51",
        "rules_version": "colony-0.7.0",
        "ballots": {"people": 0, "models": 4},
        "builds": {
            "all": {
                "suggestions": [
                    {"id": "s1", "text": "Less | luck", "from": "models", "votes": {"models_against": 3}},
                    {"id": "s2", "text": "Cheaper audits", "from": "models", "votes": {"models": 4}},
                    {
                        "id": "s3",
                        "text": "Ban loans",
                        "from": "models",
                        "decision": {"status": "veto", "reason": "loans are the point"},
                    },
                ],
                "outcome": {"status": "open"},
            }
        },
    }
    lines = builds.waiting([week])
    rows = [x for x in lines if x.startswith("| ") and "`" in x]
    assert [r.split(" | ")[0] for r in rows] == ["| Cheaper audits", "| Less / luck"]
    table = builds._vote_lines([week], "all")
    assert any("0 for, 3 against" in x for x in table)
    assert any("vetoed: loans are the point" in x for x in table)
    assert builds.waiting([]) == []


def _summary(match_id, seats_votes, week="2026-W51"):
    """A match summary where each (seat, model) cast the given votes."""
    return {
        "match_id": match_id,
        "suggestion_box": {"week": week},
        "seats": [{"seat": s, "kind": "model", "model": m} for s, m, _ in seats_votes],
        "exit_interviews": {
            str(s): {"answered": True, "votes": [{"id": k, "vote": v} for k, v in votes]}
            for s, _, votes in seats_votes
        },
    }


def test_each_model_counts_once_per_suggestion_with_its_latest_vote():
    summaries = [
        _summary("a", [(1, "m1", [("all/s1", "for")]), (2, "m2", [("all/s1", "for")])]),
        _summary("b", [(1, "m1", [("all/s1", "for")]), (3, "m3", [("all/s1", "against")])]),
        _summary("c", [(2, "m2", [("all/s1", "against")])]),  # m2 changed its mind
    ]
    tally, answered = suggestions.count_votes(summaries)
    assert tally["all/s1"] == {"for": 1, "against": 2}
    assert answered == 5


def test_voting_closes_once_ten_models_back_a_suggestion_with_two_against_at_most(tmp_path):
    week = "2026-W51"
    builds.new_week(week, tmp_path)
    rec = json.loads((tmp_path / f"{week}.json").read_text())
    rec["builds"]["all"]["suggestions"] = [
        {"id": "s1", "text": "close me", "from": "people"},
        {"id": "s2", "text": "too contested", "from": "people"},
    ]
    (tmp_path / f"{week}.json").write_text(json.dumps(rec))
    results = tmp_path / "results"
    for i in range(10):  # ten models for s1; s2 gets ten for and three against
        votes = [("all/s1", "for"), ("all/s2", "for")]
        seats = [(1, f"model-{i}", votes)] + ([(2, f"other-{i}", [("all/s2", "against")])] if i < 3 else [])
        run = results / f"run{i}"
        run.mkdir(parents=True)
        (run / f"m{i}.summary.json").write_text(json.dumps(_summary(f"m{i}", seats)))
    # The same model again in another match adds nothing.
    (results / "run0" / "again.summary.json").write_text(
        json.dumps(_summary("again", [(1, "model-0", [("all/s1", "for")])]))
    )
    box = suggestions.SuggestionBox(week, tmp_path, results)
    assert [s["key"] for s in box.open()] == ["all/s2"]
    got = suggestions.gather(week, tmp_path, results)
    assert got["closed"] == 1
    rec = json.loads((tmp_path / f"{week}.json").read_text())
    s1, s2 = rec["builds"]["all"]["suggestions"][:2]
    assert s1["votes"]["models"] == 10 and s1["voting_closed"]
    assert s2["votes"] == {**s2["votes"], "models": 10, "models_against": 3} and "voting_closed" not in s2
    assert builds.check_votes(rec) == []
    assert any("(voting closed)" in x for x in builds.waiting([rec]))
    # Once gathered, it stays out of the box.
    assert [s["key"] for s in suggestions.SuggestionBox(week, tmp_path, tmp_path / "none").open()] == [
        "all/s2"
    ]


def test_the_box_counts_a_model_once_across_matches_in_one_batch(tmp_path):
    box = suggestions.SuggestionBox("2026-W51", tmp_path, tmp_path / "none")
    answer = {"suggestions": [{"id": "m-m1-1-1", "text": "new"}]}
    box.record("m1", {1: answer})
    vote = {"votes": [{"id": "all/m-m1-1-1", "vote": "for"}]}
    box.record("m2", {1: vote, 2: vote}, {1: "a", 2: "b"})
    box.record("m3", {1: vote}, {1: "a"})
    assert box.open()[0]["votes"] == {"for": 2, "against": 0}
