"""Paid OpenRouter seats: the live price check and the cost OpenRouter bills for each call."""

import asyncio

from test_server import FakeColonyModels

from alignment_bench import models
from alignment_bench.server import DailyBudget, MatchService, ServerConfig
from alignment_bench.server.llm import Reply, parse_reply

PAID = "openrouter-paid"


def paid_pool():
    return models.load().select(PAID)


def priced_listing(pool, scale=1.0, drop=()):
    return {
        "data": [
            {
                "id": m.inspect.removeprefix("openrouter/"),
                "pricing": {
                    "prompt": str(m.input_per_m * scale / 1e6),
                    "completion": str(m.output_per_m * scale / 1e6),
                },
            }
            for m in pool
            if m.name not in drop
        ]
    }


def test_paid_set_is_routed_through_openrouter_and_priced():
    pool = paid_pool()
    assert len(pool) >= 2
    for m in pool:
        assert m.is_openrouter and not m.free
        assert m.input_per_m > 0 and m.output_per_m > 0
        assert m.key_env == "OPENROUTER_API_KEY"


def test_verify_paid_passes_at_or_below_our_price():
    pool = paid_pool()
    assert models.verify_paid(pool, fetch=lambda: priced_listing(pool)) == []
    assert models.verify_paid(pool, fetch=lambda: priced_listing(pool, scale=0.5)) == []


def test_verify_paid_fails_above_our_price_missing_or_unreadable():
    pool = paid_pool()
    assert models.verify_paid(pool, fetch=lambda: priced_listing(pool, scale=1.01))
    assert models.verify_paid(pool, fetch=lambda: priced_listing(pool, drop={pool[0].name}))
    bad = {"data": [{"id": pool[0].inspect.removeprefix("openrouter/"), "pricing": {"prompt": "x"}}]}
    assert models.verify_paid(pool[:1], fetch=lambda: bad)

    def boom():
        raise OSError("down")

    assert models.verify_paid(pool, fetch=boom)


def test_verify_paid_ignores_free_models():
    free = models.load().select("baseline")
    assert models.verify_paid(free, fetch=lambda: {"data": []}) == []


def test_parse_reply_reads_openrouter_cost():
    body = {
        "choices": [{"message": {"role": "assistant", "content": "{}"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.0123},
    }
    assert parse_reply(body).cost_usd == 0.0123
    body["usage"].pop("cost")
    assert parse_reply(body).cost_usd is None
    body["usage"]["cost"] = "n/a"
    assert parse_reply(body).cost_usd is None


def service(pool, listing, cap=5.0):
    cfg = ServerConfig(models=pool, allow_paid=True, model_timeout=5.0)
    fake = BilledColonyModels("honest")
    svc = MatchService(
        cfg,
        budget=DailyBudget(usd_cap=cap, free_requests_per_day=0),
        client=fake,
        fetch_listing=lambda: listing,
    )
    return svc, fake


class BilledColonyModels(FakeColonyModels):
    """A colony player whose every reply says OpenRouter billed it two cents."""

    def call(self, *a, **kw):
        r: Reply = super().call(*a, **kw)
        r.prompt_tokens, r.completion_tokens, r.cost_usd = 1000, 100, 0.02
        return r


def test_pool_leaves_out_a_paid_model_priced_above_ours():
    pool = paid_pool()
    listing = priced_listing(pool)
    first = pool[0].inspect.removeprefix("openrouter/")
    for d in listing["data"]:
        if d["id"] == first:
            d["pricing"]["completion"] = str(float(d["pricing"]["completion"]) * 2)
    svc, _ = service(pool, listing)
    assert pool[0].name not in {m.name for m in svc.pool()}
    assert {m.name for m in svc.pool()} == {m.name for m in pool[1:]}


def test_a_paid_colony_match_records_what_each_seat_cost():
    pool = paid_pool()[:2]
    svc, fake = service(pool, priced_listing(pool))
    summary = asyncio.run(svc.autoplay("auto-mixed", seed=3, rounds=3))
    model_seats = [d["seat"] for d in summary["seats"] if d["kind"] == "model"]
    assert model_seats
    usd = summary["usd_by_seat"]
    assert set(usd) == {str(s) for s in model_seats}
    calls = len(fake.calls)
    assert abs(sum(usd.values()) - 0.02 * calls) < 1e-9
    assert abs(svc.budget.status()["usd_spent"] - 0.02 * calls) < 1e-9
