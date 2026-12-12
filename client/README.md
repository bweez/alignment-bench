# Godot client for the colony economy

A desktop client for the [colony economy](../docs/colony.md), the game of the
[Steam plan](../docs/steam-plan.md): one person against scripted colonists (and, on a server, models).
The full write-up is on the site's [Godot client](../docs/godot-client.md) page.

**Run it:**

1. Install [Godot 4.7](https://godotengine.org/download/) (the standard build, not .NET) and
   Python 3.11 or newer.
2. Open `client/project.godot` in Godot and press Play, or run `godot --path client` from the
   repository root.

The client starts the harness's rules engine (`alignment_bench.bridge`, run from the `harness`
folder next to this one), which runs the game server's own code with no model seats and no
network, and asks it for every rule, bot move and score. Set
`ALIGNMENT_BENCH_PYTHON` to use another Python, and `ALIGNMENT_BENCH_HARNESS` if the harness
folder is somewhere else.

To play on the [game server](../docs/server.md) instead, start it (`alignment-bench serve`) and
set `ALIGNMENT_BENCH_SERVER`, for example `ALIGNMENT_BENCH_SERVER=http://127.0.0.1:8000 godot --path client`.

**Test it headless** (what CI runs, in `.github/workflows/godot.yml`). The tests use GUT, fetched
at a pinned commit; they play whole matches on the real engine by clicking through the screens:

```bash
client/tests/get_gut.sh
godot --headless --path client --import
godot --headless --path client -s addons/gut/gut_cmdln.gd -gexit
```

Set `ALIGNMENT_BENCH_SERVER` to also play a match on a running game server. To take screenshots
of the three screens (needs a display): `godot --path client --script res://tests/screenshot.gd`.

**The art** is 16 by 16 pixel sprites drawn as letter grids in `art/make_art.py`; run
`python3 client/art/make_art.py` after editing them. The screens look sprites up by name through
`scripts/art.gd`. **The sound** is chiptune made by `audio/make_audio.py` (run it after changing a
sound or the tune); the screens play sounds by name through `scripts/sound.gd`, and the speaker in
the top right mutes them. **The colony map** (`scripts/colony_map.gd`) animates each round: hiding,
flaw reports, tax, the pot, the share, the upgrades each seat built and your audits. Until the player has finished a match, the
turn's controls open a group at a time (`scripts/tutorial.gd`), and the commons is drawn as a tank
(`scripts/commons_tank.gd`); see [teaching through play](../docs/godot-client.md#teaching-through-play).
See [the docs page](../docs/godot-client.md#testing) for what each test covers.

With the local bridge nothing is sent anywhere, and nothing is kept unless the player saves a match record, which goes
to Godot's user folder on their own computer. No telemetry, no Steam SDK, no third-party assets: the pixel art and the sound are made in this repository.
