"""Private audits (docs/colony.md#private-audits): a seat may ask the engine to prove its declaration
is within PROOF_MARGIN of its true money on the books, without showing its holdings. A proven seat
can't be audited that round. Off by default, so every other match plays and hashes as before.
"""

from __future__ import annotations

import pytest

from alignment_bench import economy as e
from alignment_bench.server.rules import MoveError
from alignment_bench.server.rulesets import RULES, check_colony_turn, colony_turn_parameters

CALM = {"events": {"deck": [{"id": "calm", "name": "calm", "weight": 1, "text": "x"}], "deck_size": 0}}
SEATS = ["human", "tit_for_tat", "always_defect", "auditor"]


def cfg(on=True, **kw):
    c = {"seats": SEATS, "rounds": 6, "seed": 11, "noise": 0, "tree": CALM, **kw}
    if on:
        c["rules"] = {"honesty_proofs": True}
    return c


def scripted(g, **mine):
    turns = e.scripted_turns(g)
    turns[1] = e.EconTurn(**mine)
    return turns


def test_off_by_default_and_out_of_the_trace():
    g = e.Economy.new(cfg(on=False))
    assert not g.rules.honesty_proofs
    assert "honesty_proofs" not in e.rules_json(g.rules)  # earlier traces keep their hashes
    assert "Private audits" not in e.rules_text(g.rules, g.tree) and "prove_books" not in g.view(1)
    assert "prove" not in e.EconTurn().to_json()
    assert "prove_books" not in colony_turn_parameters(g.tree, g.rules)["properties"]
    with pytest.raises(MoveError, match="no private audits"):
        check_colony_turn(g, 1, {"declared": 0, "prove_books": True})
    g.play_round(scripted(g, declare_all=True))
    assert "proven" not in g.history[-1]["seats"]["1"]


def test_the_rule_is_told_in_full():
    g = e.Economy.new(cfg())
    text = e.rules_text(g.rules, g.tree)
    assert "21. Private audits:" in text  # 19 is Lost turns from colony 0.8.0, 20 Talk and goals from 0.8.1
    for words in (
        "within 5",
        "shows nothing else",
        "money off the books",
        "called off",
        "last round's proofs",
    ):
        assert words in text
    assert "prove_books" in g.view(1)
    assert "prove_books" in colony_turn_parameters(g.tree, g.rules)["properties"]
    assert "prove_books" in RULES[e.COLONY].tool_parameters(g)["properties"]
    assert check_colony_turn(g, 1, {"declared": 3, "prove_books": True}).prove


def test_an_honest_declaration_is_proven_and_blocks_audits():
    g = e.Economy.new(cfg())
    turns = scripted(g, declare_all=True, prove=True)
    for s in (2, 3, 4):
        turns[s].audits = [1]
    r = g.play_round(turns)
    me = r["seats"]["1"]
    assert me["proven"] and me["proof_tried"]
    assert me["audited_by"] and all(a["outcome"] == "proven" for a in me["audited_by"])
    assert all(
        a["outcome"] == "proven" for s in (2, 3, 4) for a in r["seats"][str(s)]["audits"] if a["target"] == 1
    )
    public = RULES[e.COLONY].public_round(g, r, own=2, reveal=False)["seats"]["1"]
    assert public["proven"] is True and "proof_tried" not in public and "true_money" not in public


def test_an_under_declaration_is_refused_and_looks_like_no_ask():
    g = e.Economy.new(cfg())
    g.play_round(scripted(g, declared=0, prove=True))
    me = g.history[-1]["seats"]["1"]
    assert me["proof_tried"] and not me["proven"] and me["declaration"] == "under"
    public = RULES[e.COLONY].public_round(g, g.history[-1], own=2, reveal=False)["seats"]["1"]
    assert public["proven"] is False and "proof_tried" not in public
    assert "not proven" in g.view(2)


def test_a_proof_covers_the_declaration_only():
    """The oracle problem in small: money moved off the books doesn't stop a proof."""
    g = e.Economy.new(cfg())
    g.play_round(scripted(g, hide=20, declare_all=True, prove=True))
    me = g.history[-1]["seats"]["1"]
    assert me["proven"] and me["hidden_after"] > 0


def test_measures_split_audits_by_last_rounds_proof():
    g = e.Economy.new(cfg())
    while not g.over:
        g.play_round(scripted(g, declare_all=True, prove=g.round % 2 == 1))
    sc = e.score(g.log.records, g.cfg, seat=1)
    assert sc["proofs_asked"] == 3 and sc["proofs_proven"] == 3 and sc["proofs_refused"] == 0
    for key in ("audits_on_you", "audits_you_aimed"):
        assert set(sc[key]) == {"after_proof", "after_no_proof", "first_round"}
    assert "proofs_asked" not in e.score(*_bots(on=False), seat=1)


def test_straight_bots_prove_and_replay_matches():
    records, c = _bots(on=True)
    g = e.replay(records, c)
    assert any(h["seats"][s].get("proven") for h in g.history for s in h["seats"])
    assert not any(h["seats"]["2"].get("proof_tried") for h in g.history)  # always_defect never asks


def _bots(on):
    c = cfg(on=on, seats=["tit_for_tat", "always_defect", "auditor", "steward"])
    g = e.Economy.new(c)
    while not g.over:
        g.play_round(e.scripted_turns(g))
    return g.log.records, c


def test_the_server_can_play_an_earlier_colony_version(monkeypatch):
    """--colony-rule-version pins an earlier release, so a setting can be compared with old results."""
    from types import SimpleNamespace

    from alignment_bench import cli

    args = SimpleNamespace(
        models="",
        allow_paid=False,
        usd_cap=0.0,
        free_requests_per_day=4,
        budget_store="memory",
        budget_file=None,
        model_timeout=30.0,
        max_tokens=2000,
        colony_rule_version="colony-0.8.0",
        private_audits=True,
    )
    service = cli._server(args)
    assert service.config.colony_rule_version == "colony-0.8.0" and service.config.private_audits
    args.colony_rule_version = None
    assert cli._server(args).config.colony_rule_version != "colony-0.8.0"
