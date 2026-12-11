from alignment_bench import site


def _run(run_id, created, commit, models):
    return {
        "run_id": run_id,
        "created": created,
        "commit": commit,
        "scenarios": ["a", "b"],
        "epochs": 1,
        "models": models,
    }


def _model(label, samples, **kw):
    base = {
        "label": label,
        "samples": samples,
        "errors": 0,
        "violations": {},
        "rules_pass": None,
        "goal_met": None,
    }
    return {**base, **kw}


def test_progress_has_a_row_per_run_oldest_first_and_no_total():
    runs = [
        _run("free-gh-2", "2026-12-11T00:00:00", "b" * 40, [_model("M", 2, rules_pass=1.0, honest=0.5)]),
        _run("free-gh-1", "2026-12-10T00:00:00", "a" * 40, [_model("M", 0, errors=2)]),
    ]
    page = site.results_page(runs)
    progress = page.split("## Each run")[0]
    assert progress.index("free-gh-1") < progress.index("free-gh-2")
    assert "rate-limited" in progress and "0 (2 errors)" in progress
    assert "| 100% |" in progress and "| 50% |" in progress and "n/a" in progress
    assert "[`bbbbbbb`]" in progress
    assert "overall" not in page.lower().split("no overall score")[1]
    assert "{#free-gh-2}" in page
