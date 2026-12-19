"""The daily scheduled matches must only ever seat free models."""

import re
from pathlib import Path

from alignment_bench import models

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "daily-free-matches.yml"


def text() -> str:
    return WORKFLOW.read_text()


def commands() -> str:
    """The workflow without its comments, so the explanation can mention what the commands must not do."""
    return "\n".join(line.split("#", 1)[0] for line in text().splitlines())


def test_no_paid_flags_or_other_keys():
    body = commands()
    assert "--allow-paid" not in body
    assert "usd" not in body.lower()
    for key in ("ANTHROPIC", "OPENAI", "GOOGLE_API", "XAI", "DEEPSEEK", "MISTRAL"):
        assert key not in body


def test_seats_only_a_set_of_free_openrouter_variants():
    body = commands()
    sets = set(re.findall(r"--models\s+(\S+)", body)) | set(re.findall(r'select\("([^"]+)"\)', body))
    assert sets == {"baseline"}
    chosen = models.load().select("baseline")
    assert chosen
    for m in chosen:
        assert m.free and m.inspect.endswith(":free") and m.input_per_m == 0 and m.output_per_m == 0


def test_stays_under_the_free_daily_limit():
    budget = re.findall(r"--free-requests-per-day\s+(\d+)", commands())
    assert budget and all(int(b) < 50 for b in budget)


def test_runs_after_the_free_counter_resets_and_gathers_weekly():
    body = text()
    assert '"23 0 * * *"' in body  # 00:23 UTC daily, after the 00:00 UTC reset
    assert '"40 23 * * 0"' in body  # Sundays 23:40 UTC, before the ISO week ends
    assert "alignment_bench.suggestions gather" in body
