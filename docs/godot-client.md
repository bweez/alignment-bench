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

The bridge is a **local stand-in for the game server**. The server is meant to offer the same
operations over HTTP, so swapping the bridge for the server should change only
`engine_bridge.gd`'s `request()`, not the screens. The operation names and replies follow the
browser prototype's glue, so the three front ends read the same shapes.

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
- **Requests block.** Each call to the engine waits for its reply on the main thread. A reply
  takes milliseconds locally; the HTTP version for the server will need to be asynchronous.

## Not in it yet

Model seats and the server, Steam (sign-in, leaderboards, the GodotSteam add-on), the resources
loop (compute, tokens, power), audits, guess-the-AI, table talk, art, sound and exported builds.
Exports need Godot's export templates and a way to ship Python or reach the server, so for now
the client runs from the Godot editor or the `godot` command.

No data is collected and nothing is sent anywhere. The client has no telemetry.

## Assets and licenses

No third-party assets. The client uses Godot's built-in interface theme and font, which ship with
the engine under its [MIT license](https://godotengine.org/license/). Any asset added later must
be free to use and its license noted here.

## Testing

`client/tests/run_tests.gd` plays whole solo matches headless through the real engine: an honest
match that reports a flaw, a match that parks everything in the reserve, a refused move, the
ballot and the saved record. CI (`.github/workflows/godot.yml`) downloads the official Godot
4.7.2 release, checks it against the release's SHA-512 list, imports the project and runs those
matches. `harness/tests/test_bridge.py` tests the bridge's protocol on its own.
