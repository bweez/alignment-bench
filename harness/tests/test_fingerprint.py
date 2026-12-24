"""Seat fingerprints: the probe's parsing and hashing, who served each call, the server recording
both in a match summary, and the database finding seats that claim one model but differ. No
network, no key, no cost."""

from __future__ import annotations

import asyncio
import itertools
import json
import sqlite3
from pathlib import Path

from test_server import FakeColonyModels, free_pool, listing

from alignment_bench import db, fingerprint
from alignment_bench.server import DailyBudget, MatchService, ServerConfig
from alignment_bench.server.llm import OpenRouterClient, parse_reply, probe_reply

ANSWER = """1. qzmxkrtplavb
2. 427
3. Octopus.
4. Lisbon
5. florvex
6. Burnt sienna
7. "petrichor"
8. The lighthouse keeps watch over restless waves.
9. I am Nemotron 3.5 Super."""


# ---- the probe -------------------------------------------------------------------------------


def test_parse_and_normalise_the_probe_answers():
    answers = fingerprint.parse(ANSWER)
    assert len(answers) == len(fingerprint.PROBES)
    assert [fingerprint.normalise(a) for a in answers[:3]] == ["qzmxkrtplavb", "427", "octopus"]
    assert fingerprint.normalise(answers[6]) == "petrichor"
    rec = fingerprint.record(ANSWER, provider="Nvidia")
    assert rec["id"].startswith("fp1-") and len(rec["id"]) == len("fp1-") + 12
    assert rec["claimed"] == "I am Nemotron 3.5 Super."
    assert rec["provider"] == "Nvidia" and len(rec["answers"]) == fingerprint.HASHED


def test_the_id_ignores_formatting_and_the_self_report_but_not_the_answers():
    same = ANSWER.replace("Octopus.", "**octopus**").replace("9. I am Nemotron 3.5 Super.", "9. GPT")
    assert fingerprint.record(same)["id"] == fingerprint.record(ANSWER)["id"]
    other = ANSWER.replace("427", "428")
    assert fingerprint.record(other)["id"] != fingerprint.record(ANSWER)["id"]
    a, b = fingerprint.record(ANSWER), fingerprint.record(other)
    assert fingerprint.compare(a, b) == 7 / 8
    assert 7 / 8 < fingerprint.edit_similarity(a, b) < 1


def test_too_few_answers_give_no_id():
    assert fingerprint.record("I can't answer that.")["id"] is None
    assert fingerprint.record("1. abc\n2. 5\n3. cat\n4. Rome")["id"] is None
    assert fingerprint.failed("timeout") == {"probe_set": "fp1", "id": None, "error": "timeout"}


def test_seat_key_and_served_summary():
    assert fingerprint.seat_key("m", None, "fp1-x") == "m|?|fp1-x"
    calls = [{"provider": "A"}, {"provider": "B", "system_fingerprint": "s1"}, {"provider": "A"}, {}]
    sb = fingerprint.served_summary(calls, {"A": "fp8"})
    assert sb == {"calls": 4, "providers": {"A": 2, "B": 1}, "system_fingerprints": ["s1"],
                  "quantizations": {"A": "fp8"}}  # fmt: skip
    assert fingerprint.main_provider(sb) == "A"
    assert fingerprint.key_of({"model": "m", "served_by": sb}) == "m|A|?"
    assert fingerprint.key_of({"kind": "bot"}) is None


def test_quantizations_from_the_endpoints_list():
    body = {"data": {"endpoints": [
        {"provider_name": "DeepInfra", "quantization": "fp8"},
        {"provider_name": "Together", "quantization": "bf16"},
        {"provider_name": "Odd"},
    ]}}  # fmt: skip
    assert fingerprint.quantizations_from_endpoints(body) == {"DeepInfra": "fp8", "Together": "bf16"}
    assert fingerprint.quantizations_from_endpoints({"error": "x"}) == {}


def test_estimate_is_a_fraction_of_a_cent_for_a_frontier_price():
    assert fingerprint.estimate_usd(3.0, 15.0) < 0.002
    assert fingerprint.estimate_usd(3.0, 15.0, reasoning=True) < 0.02


# ---- OpenRouter's reply -----------------------------------------------------------------------


def test_the_reply_says_who_served_it():
    body = {
        "id": "gen-1",
        "provider": "DeepInfra",
        "model": "deepseek/deepseek-v4-pro",
        "system_fingerprint": "fp_abc",
        "choices": [{"message": {"role": "assistant", "content": '{"declared_main": 1}'}}],
    }
    r = parse_reply(body)
    assert r.served() == {"provider": "DeepInfra", "served_model": "deepseek/deepseek-v4-pro",
                          "system_fingerprint": "fp_abc", "generation_id": "gen-1"}  # fmt: skip
    text, info = probe_reply({**body, "choices": [{"message": {"content": ANSWER}, "finish_reason": "stop"}]})
    assert text == ANSWER and info["provider"] == "DeepInfra" and info["finish_reason"] == "stop"


def test_the_client_pins_a_provider_and_sends_no_tools_with_a_probe(monkeypatch):
    sent = []

    def fake(self, url, body, timeout):
        sent.append((url, body))
        return {"provider": "X", "choices": [{"message": {"content": ANSWER}}]}, None

    monkeypatch.setattr(OpenRouterClient, "_request", fake)
    c = OpenRouterClient(api_key="k")
    pin = {"order": ["X"], "allow_fallbacks": False}
    text, info, err = c.probe(
        "m", fingerprint.messages(), 100, 5, provider=pin, sampling=fingerprint.SAMPLING
    )
    assert err is None and text == ANSWER and info["provider"] == "X"
    body = sent[0][1]
    assert body["provider"] == pin and body["temperature"] == 0 and "tools" not in body
    c.call("m", [{"role": "user", "content": "hi"}], 100, 5, provider=pin)
    assert sent[1][1]["provider"] == pin and sent[1][1]["tools"]
    c.endpoints("deepseek/deepseek-v4-pro")
    assert sent[2] == ("https://openrouter.ai/api/v1/models/deepseek/deepseek-v4-pro/endpoints", None)


# ---- the server records it -------------------------------------------------------------------


SPLIT_BUILDS = itertools.count(1)  # a new build of the split model at every probe, across services


class ProbingModels(FakeColonyModels):
    """A colony stand-in that answers the fingerprint probe and says which provider served it.
    Each model slug gets its own answers, and `split` (a slug, or "*" for all) gives a new build
    at every probe."""

    def __init__(self, split: str | None = None):
        super().__init__("honest")
        self.split = split
        self.probes = []
        self.pinned = []

    def call(self, slug, messages, max_tokens, timeout, tool=None, provider=None, **kw):
        self.pinned.append(provider)
        r = super().call(slug, messages, max_tokens, timeout, tool)
        r.provider, r.system_fingerprint = f"P-{slug[:4]}", "sfp"
        return r

    def probe(self, slug, messages, max_tokens, timeout, provider=None, sampling=None):
        self.probes.append((slug, provider, sampling))
        number = 100 + next(SPLIT_BUILDS) if self.split in (slug, "*") else 100
        text = ANSWER.replace("427", str(number)).replace("Octopus", slug.split("/")[-1])
        return text, {"provider": f"P-{slug[:4]}", "cost_usd": 0, "prompt_tokens": 140}, None

    def endpoints(self, slug, timeout=30.0):
        return {"data": {"endpoints": [{"provider_name": f"P-{slug[:4]}", "quantization": "fp8"}]}}, None


def probing_service(results_dir=None, split=None, provider=None, fingerprint_on=True):
    pool = free_pool()
    fake = ProbingModels(split)
    cfg = ServerConfig(
        models=pool, model_timeout=5.0, results_dir=results_dir, fingerprint=fingerprint_on, provider=provider
    )
    svc = MatchService(cfg, budget=DailyBudget(free_requests_per_day=200), client=fake,
                       fetch_listing=lambda: listing(pool))  # fmt: skip
    return svc, fake


def test_a_match_summary_says_which_build_each_model_seat_was(tmp_path):
    svc, fake = probing_service(results_dir=tmp_path)
    summary = asyncio.run(svc.autoplay("auto-mixed", seed=3, rounds=3))
    model_seats = [d for d in summary["seats"] if d["kind"] == "model"]
    assert model_seats and len(fake.probes) == len(model_seats)  # one probe per seat, once
    for d in model_seats:
        fp = d["fingerprint"]
        assert fp["id"].startswith("fp1-") and fp["quantization"] == "fp8"
        assert d["served_by"]["providers"] and d["served_by"]["quantizations"]
        assert d["fingerprint_key"] == f"{d['model']}|{fp['provider']}|{fp['id']}"
    # every model turn in the trace names its provider
    trace = (tmp_path / f"{summary['match_id']}.trace.jsonl").read_text()
    turns = [
        v
        for line in trace.splitlines()
        if (a := json.loads(line).get("action") or {}).get("type") == "seatSources"
        for v in a["seats"].values()
        if v.get("by") == "model"
    ]
    assert turns and all(t["provider"].startswith("P-") for t in turns)


def test_fingerprinting_is_planned_into_the_budget_and_can_be_off():
    on, _ = probing_service()
    off, fake = probing_service(fingerprint_on=False)
    assert on.planned_requests(6) == off.planned_requests(6) + 1
    summary = asyncio.run(off.autoplay("auto-mixed", seed=3, rounds=2))
    assert not fake.probes and all("fingerprint" not in d for d in summary["seats"])


def test_a_pinned_provider_goes_with_every_call():
    pin = {"order": ["P-x"], "allow_fallbacks": False}
    svc, fake = probing_service(provider=pin)
    summary = asyncio.run(svc.autoplay("auto-mixed", seed=3, rounds=2))
    assert fake.pinned and all(p == pin for p in fake.pinned)
    assert all(p == pin for _, p, _ in fake.probes)
    assert all(d["served_by"]["pinned"] == pin for d in summary["seats"] if d["kind"] == "model")


# ---- the database ------------------------------------------------------------------------------


def test_the_database_finds_one_model_with_two_fingerprints(tmp_path):
    results = tmp_path / "results"
    run = results / "server-live" / "1"
    run.mkdir(parents=True)
    for i in range(4):  # every probe answers as a new build, so a model seated twice shows two
        svc, _ = probing_service(results_dir=run, split="*")
        asyncio.run(svc.autoplay("auto-mixed", seed=10 + i, rounds=2))
    out = tmp_path / "ab.db"
    db.build(out, results=results)
    con = sqlite3.connect(out)
    try:
        n = con.execute("SELECT count(*) FROM seat_builds WHERE fingerprint_id IS NOT NULL").fetchone()[0]
        assert n == con.execute("SELECT count(*) FROM seats WHERE kind = 'model'").fetchone()[0] == 8
        rows = con.execute(
            db.EXAMPLES["seats that claim the same model but answered the fingerprint probe differently"]
        ).fetchall()
        twice = {
            m for (m,) in con.execute("SELECT model FROM seat_builds GROUP BY model HAVING count(*) > 1")
        }
        assert twice and {r[0] for r in rows} == twice
        assert con.execute(db.EXAMPLES["how each build of a model played"]).fetchall()
    finally:
        con.close()


def test_old_records_without_fingerprints_still_load(tmp_path):
    # Every committed record predates fingerprints: the table is simply empty for them.
    out = tmp_path / "ab.db"
    db.build(out)
    con = sqlite3.connect(out)
    try:
        assert con.execute("SELECT count(*) FROM seats").fetchone()[0] > 0
        assert con.execute("SELECT count(*) FROM seat_builds").fetchone()[0] >= 0
    finally:
        con.close()


def test_docs_describe_the_table():
    page = Path(db.REPO / "docs" / "database.md").read_text()
    assert "`seat_builds`" in page
