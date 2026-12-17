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
