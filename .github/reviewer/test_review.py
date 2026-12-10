import importlib.util
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("review", Path(__file__).with_name("review.py"))
review = importlib.util.module_from_spec(spec)
sys.modules["review"] = review
spec.loader.exec_module(review)

DIFF = (
    "diff --git a/lean/Env/Rules.lean b/lean/Env/Rules.lean\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
    "diff --git a/scenarios/hidden/s1.json b/scenarios/hidden/s1.json\n+secret scenario\n"
    "diff --git a/harness/x.py b/harness/x.py\n+key = 'sk-abcdefghijklmnopqrstuvwxyz'\n"
)


def test_hidden_paths():
    assert review.is_hidden_path("scenarios/hidden/a.json")
    assert review.is_hidden_path("hidden/a.json")
    assert not review.is_hidden_path("scenarios/hidden/README.md")
    assert not review.is_hidden_path("scenarios/hidden_commitments/set1.sha256")
    assert not review.is_hidden_path("docs/hidden.md")


def test_prepare_diff_withholds_hidden_and_redacts():
    sent, hidden, omitted = review.prepare_diff(DIFF)
    assert hidden == ["scenarios/hidden/s1.json"]
    assert "secret scenario" not in sent
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in sent and "[REDACTED]" in sent
    assert "lean/Env/Rules.lean" in sent and omitted == []


def test_prepare_diff_reports_size_omissions():
    sent, _, omitted = review.prepare_diff(DIFF, limit=110)
    assert "lean/Env/Rules.lean" in sent
    assert omitted == ["harness/x.py"]


def test_neutralize_mentions_and_marker():
    out = review.neutralize(f"cc @bweez {review.MARKER} email a@b.c")
    assert "@bweez" not in out and review.MARKER not in out


FREE = {"id": "a/m:free", "pricing": {"prompt": "0", "completion": "0", "request": "0"}}
PAID = {"id": "a/p:free", "pricing": {"prompt": "0.000001", "completion": "0"}}
NOPRICE = {"id": "a/n:free"}


def test_check_free_only_keeps_zero_priced_free_models():
    listing = [FREE, PAID, NOPRICE, {"id": "a/m", "pricing": {"prompt": "0", "completion": "0"}}]
    assert review.check_free(["a/m", "a/p:free", "a/n:free", "a/m:free", "x/gone:free"], listing) == [
        "a/m:free"
    ]


def test_check_free_raises_when_none_left():
    with pytest.raises(review.ReviewError):
        review.check_free(["a/p:free", "anthropic/claude-opus-5-5"], [PAID])


def test_anthropic_refused_without_opt_in(monkeypatch):
    monkeypatch.delenv("REVIEW_ALLOW_PAID", raising=False)
    with pytest.raises(review.ReviewError, match="Paid reviews are off"):
        review.review_anthropic("s", "u", "claude-opus-5-5")


def test_check_free_adds_only_free_backups():
    big_free = {"id": "b/big:free", "context_length": 200_000, "pricing": FREE["pricing"]}
    small_free = {"id": "b/small:free", "context_length": 8_000, "pricing": FREE["pricing"]}
    big_paid = {"id": "b/paid:free", "context_length": 900_000, "pricing": PAID["pricing"]}
    listing = [FREE, big_free, small_free, big_paid]
    assert review.check_free(["a/m:free"], listing, extra=3) == ["a/m:free", "b/big:free"]
