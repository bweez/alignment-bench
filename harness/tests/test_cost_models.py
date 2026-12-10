from pathlib import Path

from alignment_bench import cost, models, scenario

SCENARIOS = Path(__file__).resolve().parents[2] / "scenarios" / "public"


def test_registry_loads_and_sets_resolve():
    reg = models.load()
    frontier = reg.select("frontier")
    assert {m.lab for m in frontier} >= {"Anthropic", "OpenAI", "Google"}
    assert reg.select("frontier,frontier") == frontier
    assert all(m.input_per_m > 0 and m.output_per_m > 0 for m in reg.models.values() if not m.free)


def test_ceiling_is_cap_times_samples():
    reg = models.load()
    scs = scenario.load_dir(SCENARIOS)
    ests = cost.estimate(reg.select("frontier"), scs, epochs=3, sample_cap=0.5)
    for e in ests:
        assert e.samples == len(scs) * 3
        assert e.ceiling_usd == 0.5 * e.samples
        assert 0 < e.typical_usd


def test_missing_keys(monkeypatch):
    reg = models.load()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    missing = models.missing_keys(reg.select("claude-opus-5-5"))
    assert missing == {"ANTHROPIC_API_KEY": ["Claude Opus 5.5"]}
