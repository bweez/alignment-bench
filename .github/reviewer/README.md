# Automatic review

Every pull request gets two layers of checks.

## 1. Pre-commit checks (fast, deterministic)

`.pre-commit-config.yaml`, run locally on commit and in CI by `.github/workflows/pre-commit.yml`:

| Check | What it stops |
|---|---|
| `lean-no-sorry` | `sorry`, `admit`, or an `axiom` without a `-- allow-axiom: <reason>` mark |
| `lean-build` | Lean that doesn't build (skips with a warning if `lake` isn't installed; CI always builds) |
| `ruff-check`, `ruff-format` | Python lint and formatting (`ruff.toml`) |
| `harness-tests`, `tooling-tests` | failing Python tests |
| `gitleaks`, `detect-private-key` | committed keys and tokens |
| `hidden-holdout-guard` | any file under a `hidden/` folder except its README |
| `check-added-large-files` | files over 1 MB |
| YAML, TOML, JSON, merge-marker and whitespace checks | the usual small mistakes |

Set up locally:

```
pip install pre-commit
pre-commit install
```

## 2. Independent reviewer (a second model)

`.github/workflows/review.yml` runs on each pull request and posts one comment, updated in place
on every push. The reviewer is a different model from the agent that wrote the change, with its
own prompt (`prompt.md`) focused on correctness, Lean soundness, tests, security and leaks of
held-out scenarios. It's advisory: it doesn't block merging.

Before anything leaves GitHub, `review.py` drops every file under a `hidden/` path (the comment
gives only their count, never their names, since the repository is public) and redacts strings
that look like keys.

The reviewer's code and prompt always come from the base branch, so a pull request can't change
the reviewer that judges it, and pull request code never runs with the key. Pull requests from
forks are skipped, so they never reach the key either.

### Choosing the model

Set these as repository or `prd` environment **variables** (Settings > Secrets and variables >
Actions > Variables):

| Variable | Default | Meaning |
|---|---|---|
| `REVIEW_PROVIDER` | `openrouter` | `openrouter` (free models) or `anthropic` (paid) |
| `REVIEW_MODELS` | `google/gemma-4-31b-it:free,nvidia/nemotron-3.5-super-vl:free` | OpenRouter: free models to try in order. Anthropic: one model id |
| `REVIEW_ALLOW_PAID` | unset | must be `true` before any paid model runs |

Free mode only accepts model ids ending in `:free` that OpenRouter's live list prices at $0,
sends one model per request with no fallback beyond the listed free models (if they're all rate limited it tries up to three other free models from the same live list, which pass the same $0 test), caps the price at 0, and fails if a
reply reports any cost. The key is `OPENROUTER_API_KEY` in the `prd` environment.

To switch to a paid Claude reviewer later: add `ANTHROPIC_API_KEY` to the `prd` environment, then
set `REVIEW_PROVIDER=anthropic`, `REVIEW_MODELS=claude-opus-5-5` and `REVIEW_ALLOW_PAID=true`.
That reviewer uses adaptive thinking at high effort, with Anthropic's server-side refusal
fallback on.

Free OpenRouter endpoints may keep or train on what they're sent, depending on your OpenRouter
privacy settings. The diff of a private repository is sent to them, held-out files excepted.
