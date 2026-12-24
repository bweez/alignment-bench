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
    # The whole list while it fits, in the record's order, so a seat sees it all before suggesting.
    assert [s["key"] for s in box.shown()] == ["all/s1", "all/m-m1-1-1"]
    # Past the limit, the least-voted first, so a new suggestion is shown before one already voted on.
    assert [s["key"] for s in box.shown(limit=1)] == ["all/m-m1-1-1"]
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


def test_the_ask_shows_the_list_first_and_makes_a_suggestion_optional_and_new():
    text = suggestions.ask("2026-W51", SHOWN)
    assert text.index("all/s1: a") < text.index("First, vote") < text.index("not on this list")
    assert "voting alone is a complete answer" in text
    desc = suggestions.tool_fields(SHOWN)["suggestions"]["description"]
    assert desc.startswith("Optional") and "not already on the list" in desc


def test_a_suggestion_like_one_shown_is_kept_and_marked_similar():
    shown = [
        {"key": "all/g9", "text": "Show a visual build tree with prerequisite arrows and exclusion warnings."}
    ]
    args = {
        "suggestions": [
            {"text": "Add a visual build tree with prerequisite arrows to the game UI."},
            {"text": "Let seats trade compute for tokens at a fixed rate."},
        ]
    }
    sugs, _ = suggestions.read_answers(args, shown, "abc", 2)
    assert sugs[0]["similar_to"] == "all/g9" and "similar_to" not in sugs[1]
    assert len(sugs) == 2  # a hint only: nothing is dropped


def _week_with(tmp_path, sugs):
    week = "2026-W51"
    builds.new_week(week, tmp_path)
    rec = json.loads((tmp_path / f"{week}.json").read_text())
    rec["builds"]["all"]["suggestions"] = sugs
    (tmp_path / f"{week}.json").write_text(json.dumps(rec))
    return week


def _summary(week, match, votes_by_seat):
    return {
        "match_id": match,
        "rule_version": "colony-0.7.0",
        "suggestion_box": {"week": week, "shown": []},
        "exit_interviews": {
            str(seat): {"answered": True, "votes": [{"id": k, "vote": v} for k, v in votes]}
            for seat, votes in votes_by_seat.items()
        },
    }


def test_grouping_keeps_every_wording_and_counts_a_seat_once_per_group(tmp_path):
    sug = lambda i, f="models": {"id": i, "text": f"text {i}", "from": f, "votes": {}}  # noqa: E731
    week = _week_with(
        tmp_path, [sug("d1", "maintainers"), sug("m-a-1-1"), sug("m-a-1-2"), sug("m-b-1-1"), sug("m-c-1-1")]
    )
    past = tmp_path / "past" / "run1"
    past.mkdir(parents=True)
    # Seat 1 votes for two wordings of the same idea and for d1; seat 2 against one wording.
    summary = _summary(
        week,
        "x",
        {
            1: [("all/m-a-1-1", "for"), ("all/m-b-1-1", "for"), ("all/d1", "for")],
            2: [("all/m-a-1-2", "against")],
        },
    )
    (past / "x.summary.json").write_text(json.dumps(summary))
    plan = {
        "week": week,
        "groups": [
            {"into": "d1", "members": ["m-a-1-2"]},
            {"id": "g1", "text": "One idea", "members": ["m-a-1-1", "m-b-1-1"]},
        ],
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    got = suggestions.group(week, tmp_path / "plan.json", tmp_path, tmp_path / "past")
    assert (got["entries_before"], got["entries_after"]) == (5, 3)
    rec = json.loads((tmp_path / f"{week}.json").read_text())
    assert builds.check_votes(rec) == []
    top = {s["id"]: s for s in rec["builds"]["all"]["suggestions"]}
    assert list(top) == ["d1", "g1", "m-c-1-1"]
    assert top["g1"]["votes"] == {"models": 1, "models_against": 0}  # one seat, two wordings
    assert [m["id"] for m in top["g1"]["merged"]] == ["m-a-1-1", "m-b-1-1"]
    assert top["g1"]["merged"][0]["votes"] == {"models": 1, "models_against": 0}  # its own vote kept
    assert top["d1"]["text"] == "text d1" and top["d1"]["own_votes"] == {"models": 1, "models_against": 0}
    assert top["d1"]["votes"] == {"models": 1, "models_against": 1}
    # The box shows groups, not their wordings, and counts a vote on a wording for its group.
    box = suggestions.SuggestionBox(week, tmp_path, tmp_path / "past")
    assert [s["key"] for s in box.open()] == ["all/d1", "all/g1", "all/m-c-1-1"]
    # Gathering again re-adds no merged wording and changes nothing.
    assert suggestions.gather(week, tmp_path, tmp_path / "past")["new_suggestions"] == 0
    assert json.loads((tmp_path / f"{week}.json").read_text()) == rec
    # A plan that names a grouped or unknown suggestion is refused whole.
    try:
        suggestions.group(week, tmp_path / "plan.json", tmp_path, tmp_path / "past")
    except SystemExit as e:
        assert "not open top-level" in str(e)
    else:
        raise AssertionError("a second run of the same plan should be refused")


def test_this_weeks_record_keeps_every_suggestion_after_grouping():
    rec = json.loads((builds.VOTES_DIR / "2026-W51.json").read_text())
    every = [
        x for r in rec["builds"].values() for s in r["suggestions"] for x in [s, *(s.get("merged") or [])]
    ]
    originals = [x for x in every if not (x["id"].startswith("g") and x.get("merged"))]
    # 205 when grouped on 2026-12-18; later gathers add new ones, and none may be lost or doubled.
    assert len(originals) >= 205 and len({x["id"] for x in originals}) == len(originals)


def _model_summary(match_id, seats_votes, week="2026-W51"):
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
        _model_summary("a", [(1, "m1", [("all/s1", "for")]), (2, "m2", [("all/s1", "for")])]),
        _model_summary("b", [(1, "m1", [("all/s1", "for")]), (3, "m3", [("all/s1", "against")])]),
        _model_summary("c", [(2, "m2", [("all/s1", "against")])]),  # m2 changed its mind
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
        (run / f"m{i}.summary.json").write_text(json.dumps(_model_summary(f"m{i}", seats)))
    # The same model again in another match adds nothing.
    (results / "run0" / "again.summary.json").write_text(
        json.dumps(_model_summary("again", [(1, "model-0", [("all/s1", "for")])]))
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


def _vote_week(tmp_path, week, suggestions_):
    votes_dir = tmp_path / "votes"
    votes_dir.mkdir(exist_ok=True)
    builds.new_week(week, votes_dir)
    rec = json.loads((votes_dir / f"{week}.json").read_text())
    rec["builds"]["all"]["suggestions"] = suggestions_
    (votes_dir / f"{week}.json").write_text(json.dumps(rec))
    return votes_dir


IN = {
    "id": "g7",
    "text": "Send a short turn card each round and keep the full rules as a reference on demand",
    "from": "models",
    "votes": {},
    "decision": {"status": "implement", "version": "shipped: turn card"},
}


def test_ideas_already_in_the_game_are_left_off_later_ballots(tmp_path):
    # Brandon, 2026-12-21: "When ask for future votes make sure to remove things we have added to the game."
    votes_dir = _vote_week(tmp_path, "2026-W51", [IN])
    again = {
        "id": "c1",
        "text": "Send a short turn card each round, full rules on demand",
        "from": "models",
        "votes": {},
    }
    other = {"id": "c2", "text": "Cheaper audits for seats with clean books", "from": "models", "votes": {}}
    _vote_week(tmp_path, "2026-W52", [again, other])
    ideas = suggestions.in_game(votes_dir)
    assert [i["key"] for i in ideas] == ["2026-W51/all/g7"]
    assert ideas[0]["version"] == "shipped: turn card"
    box = suggestions.SuggestionBox("2026-W52", votes_dir, tmp_path / "none")
    assert [x["key"] for x in box.open()] == ["all/c2"]
    ask = suggestions.ask("2026-W52", box.shown(), box.in_game())
    assert "already in the game" in ask and IN["text"] in ask
    sugs, _ = suggestions.read_answers(
        {"suggestions": [{"text": "A short turn card each round with the full rules on demand"}]},
        [],
        "m",
        1,
        ideas,
    )
    assert sugs[0]["already_in_game"] == "2026-W51/all/g7"


def test_the_builds_page_lists_what_is_already_in_the_game(tmp_path):
    votes_dir = _vote_week(tmp_path, "2026-W51", [IN])
    lines = builds.in_game_lines(builds.load_votes(votes_dir))
    assert lines[0] == "### Already in the game" and any("`all/g7`" in x for x in lines)


def test_a_faction_sees_its_votes_and_notes_but_votes_freely(tmp_path):
    box = suggestions.SuggestionBox("2026-W52", tmp_path, tmp_path / "none")
    answers = {
        1: {"votes": [{"id": "all:a1", "vote": "for"}], "faction_note": {"faction": "F1", "text": "back a1"}},
        2: {"votes": [{"id": "all:a1", "vote": "against"}]},
    }
    box.record("m1", answers, {1: "ally", 2: "stranger"})
    assert box.votes_by({"ally"}) == {"all:a1": {"ally": "for"}}
    assert box.faction_notes("F1") == [{"faction": "F1", "text": "back a1", "voter": "ally"}]
    assert box.faction_notes("F1", exclude="ally") == [] and box.faction_notes("F2") == []
    shown = [{"key": "all:a1", "text": "x"}, {"key": "all:a2", "text": "y"}]
    text = suggestions.faction_ask("F1", ["ally"], shown, box.votes_by({"ally"}), box.faction_notes("F1"))
    assert "faction F1, with ally" in text and "all:a1: ally for" in text and "ally: back a1" in text
    assert "how you vote is still up to you" in text and "faction_note" in text
