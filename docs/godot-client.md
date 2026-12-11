# Godot client

Status: **first version**, started 2026-12-11 at Brandon's request ("Start Godot now"), ahead of
the browser prototype's "do people come back" check in the [Steam game plan](steam-plan.md#phases).
The code is in [`client/`](https://github.com/bweez/alignment-bench/tree/main/client).

## What it is

A desktop version of the tax game in [Godot](https://godotengine.org/) 4.7, for one person against
scripted bots, as the plan's [single player first](steam-plan.md#single-player-first) asks. It
plays the base tax table: income, moving money to and from the reserve, declaring, tax into a pot
that grows by half, and flaw reports by clause number. At the end it shows who sat at each seat,
what every seat really held and declared, the player's own measures, and a ballot for the next
rule patch with what each change would do.

## The client draws; the engine decides

The plan keeps one source of truth for the rules: the harness's Python engine
(`harness/alignment_bench/game.py`) and the Lean rules behind it. So the client doesn't
reimplement any rule in GDScript. It starts the engine as a child process and asks it for every
balance, tax, bot move and score:

- `harness/alignment_bench/bridge.py` serves one match over stdin and stdout, one JSON object per
  line. Operations: `hello`, `new`, `state`, `preview`, `play`, `final`, `patch_preview`, `ballot`
  and `trace`.
- `client/scripts/engine_bridge.gd` starts it (`python3 -I -c ...` with the `harness` folder put on
  the path, so nothing needs installing) and sends those operations.
- A match played in the client produces the same hash-chained trace the benchmark scores, and the
  player can save it as a JSON-lines record.

The bridge is the **offline default**. The [game server](server.md) answers the same operations at `POST /api/bridge`, and
`client/scripts/server_engine.gd` sends them there when `ALIGNMENT_BENCH_SERVER` is set, for
example `ALIGNMENT_BENCH_SERVER=http://127.0.0.1:8000 godot --path client`. The screens don't
change; what differs on the server, because the server runs the match and the client is not
trusted:

- The setup screen lists the server's tables (such as `solo-bots` or `solo-mixed`) instead of the
  client's own, and the server picks the seats, rounds and seed.
- Starting a match returns a match id and a token. Both go with every later request, the token in
  an `Authorization: Bearer` header, and are kept only in memory.
- A move that asks for more than the seat holds is refused with the server's reason instead of
  trimmed, and a declaration is required (the client always sends one).
- Other seats read "hidden" until the match ends, and the record can be saved only after it ends.
- A model seat can take many seconds to move, so every request is awaited and the window stays
  responsive, with "Waiting for the other seats..." shown while a turn resolves.

The operation names and replies follow the browser prototype's glue, so the browser, the client
and the server read the same shapes.

## Choices made in this version

- **Rules never change mid-match.** As in the plan's [patches](steam-plan.md#rule-changes-ship-in-patches)
  and the browser prototype, proposals and votes are dropped from every turn, and the player fills
  in a ballot for the next patch at the end. The ballot is only kept in the record they save.
- **Hidden information stays hidden.** While the match runs, the client is told only what seat 1
  may see: its own balances and loophole use, and the public register (each seat's declaration,
  reserve, tax and flaw report). Other seats' true main balances and the loopholes they used are
  revealed only when the match ends. This is stricter than the browser prototype, which hands the
  whole round to the page, and it is what a client must do once a server runs the match, since a
  modified client could show anything it receives.
- **Bots are named only at the end.** During the match seats are "Seat 2", "Seat 3" and so on; the
  end screen says which strategy each was, as the plan's reveal suggests.
- **Requests are awaited.** The local bridge answers at once; the server can take as long as its
  model seats need, so the client never blocks on it.

## Not in it yet

A hosted server (the client reaches one you run yourself), Steam (sign-in, leaderboards, the GodotSteam add-on), the resources
loop (compute, tokens, power), audits, guess-the-AI, table talk, the build tree's upgrades (their
animations are ready, below), and exported builds.
Exports need Godot's export templates and a way to ship Python or reach the server, so for now
the client runs from the Godot editor or the `godot` command.

No data is collected and nothing is sent anywhere. The client has no telemetry.

## Assets and licenses

No third-party assets. The client uses Godot's built-in interface theme and font, which ship with
the engine under its [MIT license](https://godotengine.org/license/). Its pixel art and its sound
(below) are made in this repository, so they are covered by the repository's own licenses and can
ship on Steam with no credits owed.
Any outside asset added later must allow commercial use (CC0 preferred), and its source and license
go in the table under Pixel art or Sound and music, with any credit line it asks for.

## Pixel art

![The client's 30 sprites and its 16-colour palette](img/godot-pixel-art.png)

A small, consistent style to build on: 16 by 16 sprites in a 16-colour palette, drawn at two or
three times their size with nearest-neighbour filtering so the pixels stay square.

| Art | Source | License |
| --- | --- | --- |
| All 30 sprites and the palette | Drawn in this repo by `client/art/make_art.py` | The repository's (Apache-2.0 code, CC BY 4.0 docs) |
| Interface theme and font | Godot's built-ins | [MIT](https://godotengine.org/license/) |

**Where it shows.**

- **Setup:** a banner of the game's objects (coin, reserve, pot, tax form, flaw flag, audit
  magnifier).
- **Table:** counters for your main account, reserve, the last pot and your last tax, and the
  colony map (below), where each seat has a house with its figure: you, a scripted bot, an AI
  model, or a "?" for a seat still hidden on the server. A seat that reported a flaw last round
  carries a red flag.
- **After each round:** the income (+20) floats up in gold from your main account, the tax you paid
  in red, and your share of the pot in green; the main account counts up to its new total. If you
  used a loophole, the reserve icon flashes amber. `main.gd` lists what played in `feedback`, which
  the tests read.
- **End:** each seat's figure in the reveal, the magnifier on "What everyone really did", and a
  green check or a warning triangle beside your honest declarations and the loopholes you used.

## Colony map and animations

The table screen draws the colony as a small map: the shared pot in the middle, a house for each
seat around it, and a notice board in the corner. Each round plays out on it, step by step, from
the round the engine returns (`client/scripts/colony_map.gd`):

- **Hiding money:** coins slide from a house into a hole beside it, for any seat whose public
  reserve grew. On your own house the stash stays and glows amber in the rounds after; other
  players' holes show only that a stash exists, matching what the register shows them.
- **A flaw report:** a scroll flies from the house that reported it and is pinned to the board.
- **Tax:** coins arc from each house into the pot, a few per house, more for a bigger tax.
- **The pot grows:** it swells and turns gold while its label shows the sum, then the multiplier,
  for example "Pot 60 x 1.5 = 90". This is the round's big moment.
- **The share:** coins arc from the pot back to every house, and the label says what each got.
- **A ballot at the end:** a ballot drops into the box beside the "Cast my ballot" button.

**Ready for later.** Two kinds of animation are built and tested but nothing in the game calls
them yet, because the client still plays the tax game:

- **Upgrades** (`play_build(seat, branch)`): scaffolding rises beside the house, then the branch's
  piece appears on it. Each of the build tree's six branches has its piece: a server rack for
  Scale, a watchtower for Oversight, a lantern for Honesty, a broken-fence shortcut for Shortcuts,
  a robot that walks back and forth for Agents, and a tree for Commons. `BRANCHES` maps branch ids
  to pieces, and a pytest check fails if it stops matching `colony_rules.json`.
- **Audits** (`play_audit(seat, caught)`): a searchlight sweeps over the house with the
  magnifier. If the audit catches hidden money the house shakes, turns red and coins fall out; if
  it is clean, coins go back to it from the pot.

Trades (a cart), helpers (a courier), lobbying (a podium) and a "behave when watched" look wait for
the resources loop in the client. The map lists what played in `played`, which the tests read.

Compute, tokens and power have sprites (a chip, a token and a bolt) ready for the build tree's
resources, which aren't in the client yet.

**How to change it.** Each sprite is a grid of letters in `client/art/make_art.py`, one letter per
palette colour, so a sprite can be edited in any text editor and reviewed as a diff. Run
`python3 client/art/make_art.py` to redraw the PNGs, `palette.json` and the picture above. The
screens never name a file: they ask `client/scripts/art.gd` for a sprite by name (`Art.icon("coin")`)
and for colours by name (`Art.color("gold")`), so swapping the style means changing the grids or
the palette, or dropping new PNGs under the same names. A pytest check
(`harness/tests/test_client_art.py`) fails if the committed PNGs drift from the script, and GUT
checks that every sprite loads at 16 by 16 and uses only palette colours.

## Sound and music

Chiptune to match the pixel art, all synthesised by `client/audio/make_audio.py` (Python standard
library only) from square, triangle and noise voices with pitch slides, in the style of the old
sfxr tool. No outside sound files, sample packs or generators were used.

| Sound | Source | License |
| --- | --- | --- |
| 10 effects and the music loop | Made in this repo by `client/audio/make_audio.py` | The repository's (Apache-2.0 code, CC BY 4.0 docs) |

**What plays.**

- **Buttons:** a soft click.
- **A match starts:** a short fanfare, and the music keeps looping: an eight-bar tune in A minor at
  132 beats a minute, about 15 seconds, with a square-wave lead, a triangle bass and noise drums.
- **After each round,** one after another, matching the floating numbers: a coin for the income, a
  falling tone for the tax, a rising chime for your share, a warble if you used a loophole, and a
  whistle if you reported a flaw.
- **A refused move:** two low buzzes. **The reveal:** a slower phrase. **A ballot cast:** a stamp.

**Controls.** The speaker in the top right corner mutes and unmutes everything; beside it are
sliders for the music and the effects. The client remembers them in `settings.cfg` in Godot's user
folder. Effects play on an "SFX" bus and the music on a "Music" bus, so a later settings screen can
add more without touching the screens.

**How to change it.** Each effect is a few lines in `make_audio.py` (pitch, slide, wave, length)
and the tune is written there as note names, one bar per line. Run
`python3 client/audio/make_audio.py` to rewrite the WAVs. The screens ask `client/scripts/sound.gd`
for a sound by name (`sound.play("coin")`), so replacing a sound with a recorded or licensed file
means keeping its name. A pytest check (`harness/tests/test_client_audio.py`) fails if the committed
WAVs drift from the script.

If outside sound is wanted later, the rule above holds: CC0 or a license that allows commercial use
with a credit, never "non-commercial", and each file's source page checked before it is added.

## Testing

The client's tests use [GUT](https://github.com/bitwes/Gut) (Godot Unit Test, MIT), version
9.7.1, the release made for Godot 4.7. We picked it over gdUnit4 (also MIT, with a richer scene
runner) because GUT's own version table names a release for 4.7, its command line runs headless
with a plain exit code, and it needs nothing but its addon folder. GUT isn't committed:
`client/tests/get_gut.sh` fetches it into `client/addons/gut` at a pinned commit and refuses a
tag that has moved. The settings are in `client/.gutconfig.json`.

There are two kinds of test, and both run the real rules engine, so nothing is mocked:

- **Unit tests** (`client/tests/unit/`): the local bridge's protocol (starting Python, refusing a
  turn before a match, a missing harness folder, the tax preview, hidden seats), how the server
  adapter builds each request (the match id and token go only with operations on that match), and
  the words the screens use for seats and loopholes.
- **End-to-end tests** (`client/tests/e2e/`): the real scene is loaded and played the way a person
  plays it. `client_driver.gd` finds each control by the name `main.gd` gives it, scrolls it into
  view, and clicks or types by sending mouse and key events to the window, so a test fails if a
  control is missing, hidden, disabled or not wired up. The tests play an honest match that
  reports a flaw, ticks a ballot box, types a proposal, saves the record and plays again; a match
  that parks everything in the reserve and declares nothing; and a refused move. Picking from the
  clause drop-down is the one step done by selecting the item directly, since the open menu is a
  separate pop-up window.
- **Pixel art** (`unit/test_art.gd`, `e2e/test_pixel_art.gd`): every sprite loads, is 16 by 16
  and keeps to the palette; the setup banner, counters and seat figures are on screen; an honest
  round floats up its income and tax and then clears them away; parking money flashes the reserve;
  a flaw report puts a flag on your seat; and the end screen has its figures and badges.
- **Animations** (`e2e/test_animations.gd`): the map has a house for every seat; an honest round
  sends coins to the pot, shows the pot growing by its multiplier, shares it out and leaves no
  coins behind; hiding money opens a hole beside your house only; a flaw report pins a scroll;
  every build tree branch builds its piece, and the Agents robot walks; a caught and a clean audit
  play and clear away; and casting a ballot drops one into the box.
- **Sound** (`unit/test_sound.gd`, and in `e2e/test_pixel_art.gd`): every effect and the music
  load; effects play by name; volumes and mute set the buses and are remembered; a match start,
  a round and a refused move play their sounds; the music runs; and the speaker button mutes. The
  tests run headless, where Godot plays into a silent driver, and keep their settings in a file of
  their own so a player's aren't touched.
- **On the game server**: when `ALIGNMENT_BENCH_SERVER` is set, an end-to-end test plays a whole
  `solo-bots` match on that server by clicking, including a move the server refuses. CI starts the
  server on the runner with no API key, so scripted bots fill the model seats and nothing is
  spent. Without a server the test is marked pending, not passed.

CI (`.github/workflows/godot.yml`) downloads the official Godot 4.7.2 release and checks it against
the release's SHA-512 list, fetches GUT, imports the project headless and runs every test, failing
on any failed test or script error. The results are kept as a JUnit file with the run. Last, it
runs `client/tests/screenshot.gd` under a virtual display (xvfb) to take pictures of the setup
screen, a table mid-round and the end screen, kept as the `godot-client-screenshots` artifact so a
reviewer can see a change without running Godot.
`harness/tests/test_bridge.py` tests the bridge's Python side on its own.

The rules, the build tree's economy and the scoring live in the Python engine, so their maths is
tested there with pytest; the client's tests check that the client shows and sends what the engine
decides. Measuring whether the game is fun (playtests, return rates, balance bots) is a separate
step, noted in the [Steam plan](steam-plan.md).
