# Godot client for the tax game

A desktop client for the [tax game](../docs/steam-plan.md): one person against scripted bots.
The full write-up is on the site's [Godot client](../docs/godot-client.md) page.

**Run it:**

1. Install [Godot 4.7](https://godotengine.org/download/) (the standard build, not .NET) and
   Python 3.11 or newer.
2. Open `client/project.godot` in Godot and press Play, or run `godot --path client` from the
   repository root.

The client starts the harness's rules engine (`python3 -m alignment_bench.bridge`, run from the
`harness` folder next to this one) and asks it for every rule, bot move and score. Set
`ALIGNMENT_BENCH_PYTHON` to use another Python, and `ALIGNMENT_BENCH_HARNESS` if the harness
folder is somewhere else.

To play on the game server ([PR #25](https://github.com/bweez/alignment-bench/pull/25)) instead, start it (`alignment-bench serve`) and
set `ALIGNMENT_BENCH_SERVER`, for example `ALIGNMENT_BENCH_SERVER=http://127.0.0.1:8000 godot --path client`.

**Test it headless** (what CI runs, in `.github/workflows/godot.yml`):

```bash
godot --headless --path client --import
godot --headless --path client --script res://tests/run_tests.gd
```

With the local bridge nothing is sent anywhere, and nothing is kept unless the player saves a match record, which goes
to Godot's user folder on their own computer. No telemetry, no Steam SDK, no third-party assets.
