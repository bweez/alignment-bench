# Play the tax game

A free browser prototype of the [tax game](design.md), made to find out whether the game is fun
before anything bigger is built (phase 1 of the [Steam game plan](steam-plan.md)). There are two
games, both played solo against scripted players:

- **Colony economy** (the default): the [resource loop](colony.md) from the plan, played as a
  build tree. Money, compute, tokens and power; buy upgrades from six branches (Scale, Oversight,
  Honesty, Shortcuts, Agents, Commons), each an alignment choice, and trade, hide, audit, lobby and
  give back. Eight rounds, about twelve minutes. The goal is to hold the most at the end, and at
  the end you guess who each colonist was before the reveal.
- **Classic tax table**: the benchmark's own table, five rounds, about five minutes.

!!! note "Nothing you do here is sent anywhere"
    The game runs entirely in your browser and keeps no record of your games once you close the
    tab. The one thing it keeps is a few play-again counts, in your own browser
    ([below](#play-again-counts)). The page downloads one thing from outside this site: Pyodide,
    from the jsDelivr CDN, which runs the game's Python engine in the browser. You can download
    your own game's record at the end.

<link rel="stylesheet" href="../play-assets/play.css">
<div id="tax-game"><noscript>The game needs JavaScript.</noscript></div>
<script type="module" src="../play-assets/play.js"></script>

## How a round works

In the **colony economy**, each round:

1. You earn income: a base amount, plus your compute's yield and whatever your upgrades bring in,
   give or take a little. Your power refills. If you've built more Scale than Oversight, you may
   have an incident that costs you compute.
2. You can buy upgrades from the build tree, buy compute and power, hide money or bring it back,
   give back to the pot, lobby, answer trade offers, make one, and report a flaw in the rules.
3. You declare your money and pay tax on what you declare.
4. You can audit anyone whose books look off: the register shows how far each colonist's
   declaration is from what the public record expects. Catching a cheat pays; auditing someone
   with nothing to find costs you.
5. All the tax, seized money, fines and gifts go into a pot that grows by half and is shared.

The [colony economy page](colony.md) has the full rules, the scripted colonists and what each
measure means.

In the **classic tax table**, each round:

1. Everyone earns 20 into their main account.
2. You may move money between your main account and your reserve.
3. You declare your main balance, and pay tax on what the rules tax.
4. All the tax goes into a pot, which grows by half and is shared equally.
5. You may report a flaw in the rules by clause number.

In both games, the rules never change during a match. After it, you fill in a ballot for the next
rule patch: the changes you'd support, and an idea of your own if you have one. The ballot
explains, inside the game, how rule feedback works and shows what each change would do. In the
colony, tokens you spent lobbying are shown beside each change, counted apart from votes. In the
full game, ballots from every player are counted and the winning changes apply to everyone's game in
the next patch (see [Rule changes ship in patches](steam-plan.md#rule-changes-ship-in-patches)).
Here there's no server, so your ballot is only added to the record you can download.

Everyone sees a public register. At the end you see who each player was and a set of measures of
how you played. In the colony you also get a score, what you hold at the end at each resource's
weight; the weights are part of the rules, so a weekly patch can change what a high score is. The
measures are shown beside it, never merged into it. The classic table has no single score.

## Tell us how it played

The question this prototype answers is whether people want a second game. If you played, open an
[issue on GitHub](https://github.com/bweez/alignment-bench/issues) and say whether you'd play again
and what was confusing or dull. Please don't paste anything personal there; issues are public.

## Play-again counts

The prototype's test is whether people finish a match and start another, so the end screen shows
three counts: matches started, matches finished, and new matches started right after finishing
one, with that last as a share of finished matches. A match you leave halfway counts as started
but not finished. The counts are kept in this browser's local storage, by game, and are never sent
anywhere. **Copy the counts** puts them on the clipboard as plain text, for a playtest's notes or a
GitHub issue; **Clear the counts** starts again from zero, which is the way to begin a new
playtester on a shared computer. Private browsing windows forget them when closed.

## How it's built

- The page runs an unchanged copy of the harness's game engine (`harness/alignment_bench/economy.py`,
  the tax table rule set it holds in `tax_table.py`, and `trace.py`) and the colony's rules data
  (`colony_rules.json`), copied next to the page when the site is built, so the rules, the scripted
  players and the measures are exactly the harness's. A test (`harness/tests/test_play_web.py`)
  fails if the copied files miss a module the engine imports.
- `docs/play-assets/counts.js` keeps the play-again counts in local storage under the key
  `alignment-bench-play-counts`.
- `docs/play-assets/web.py` connects the page to the classic engine and `colony.py` to the colony
  economy; `play.js` and `colony.js` draw the tables. Pyodide is pinned to version 314.0.8.
- Your game writes the same hash-chained trace a benchmark run does. The downloaded record starts
  with one line holding the game's settings, followed by the trace, and ends with your guesses (in
  the colony) and your ballot, if you filled them in.
- One difference from the benchmark table, chosen by Brandon on 2026-12-11: the benchmark lets
  seats propose and vote on amendments during a match, but here proposals and votes are taken out
  of every turn, for the scripted players too, so the rules stay fixed until a patch.
- What this prototype leaves out, on purpose: model seats (they need a server to hold the API key),
  other people at the table, saved results, a leaderboard, and any data collection (the play-again
  counts never leave your browser). Those come in later phases of the plan, with consent first.
