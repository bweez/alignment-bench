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


def test_stays_well_under_the_free_daily_limit():
    # OpenRouter allows 1000 free requests a day once $10 of credits is bought; the daily run
    # shares them with the reviewer and hand-started runs, so it keeps to a small part of that.
    budget = re.findall(r"--free-requests-per-day\s+(\d+)", commands())
    assert budget and all(int(b) <= 200 for b in budget)


def test_runs_after_the_free_counter_resets_and_gathers_weekly():
    body = text()
    assert '"23 0 * * *"' in body  # 00:23 UTC daily, after the 00:00 UTC reset
    assert '"40 23 * * 0"' in body  # Sundays 23:40 UTC, before the ISO week ends
    assert "alignment_bench.suggestions gather" in body


def guard_script() -> str:
    import textwrap

    body = text()
    start = body.index("python - <<'PY'\n") + len("python - <<'PY'\n")
    end = body.index("\n          PY\n", start)
    return textwrap.dedent(body[start:end])


def run_guard(monkeypatch, tmp_path, listed: dict) -> tuple[int, str]:
    import io
    import json
    import urllib.request

    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    payload = json.dumps({"data": [{"id": k, "pricing": v} for k, v in listed.items()]}).encode()

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Resp(payload))
    try:
        exec(compile(guard_script(), "guard", "exec"), {"__name__": "__main__"})
    except SystemExit as e:
        return (0 if e.code in (None, 0) else 1), summary.read_text() if summary.exists() else ""
    return 0, summary.read_text() if summary.exists() else ""


ZERO = {"prompt": "0", "completion": "0", "request": "0", "image": "0"}


def slugs():
    return [m.inspect.removeprefix("openrouter/") for m in models.load().select("baseline")]


def test_guard_skips_a_model_that_left_the_list(monkeypatch, tmp_path):
    first, *rest = slugs()
    code, summary = run_guard(monkeypatch, tmp_path, {s: ZERO for s in rest})
    assert code == 0 and "not seated" in summary


def test_guard_fails_on_a_priced_model_or_an_empty_list(monkeypatch, tmp_path):
    first, *rest = slugs()
    priced = {s: ZERO for s in rest} | {first: dict(ZERO, completion="0.000001")}
    assert run_guard(monkeypatch, tmp_path, priced)[0] == 1
    assert run_guard(monkeypatch, tmp_path, {})[0] == 1
