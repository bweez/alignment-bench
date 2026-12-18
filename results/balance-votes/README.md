# Balance votes, a week at a time

Each build on the colony tree is left unbalanced on purpose (Brandon, 2026-12-12: "I want to leave
them unblanced and then use the weekly vote system to poll suggestions on balance. This can be a
place to capture voting long term."). This folder is the long-term record of those suggestions and
votes. The site's [Builds and balance votes](https://bweez.github.io/alignment-bench/builds/) page
is built from it.

## One file per week

`<ISO week>.json`, for example `2026-W51.json`. Open a new week with

```bash
cd harness
python -m alignment_bench.builds new-week 2026-W51
```

which lists every build of the newest simulation with no votes. Model seats' suggestions and
votes from the week's server matches are added with

```bash
python -m alignment_bench.suggestions gather 2026-W51
```

which opens the week first if it has no file, adds each new model suggestion under `all` and counts
the votes model seats cast. It never changes a suggestion's text, people's votes, a decision, an
outcome or the week's groups. It refuses a week that already has
a file, so a past week is never rewritten: new weeks add files. Fill a week in by hand (or by the
game server once it exists) as suggestions and votes come in, and record the outcome when the
week's patch ships.

## What a week holds

```json
{
 "week": "2026-W51",
 "rules_version": "colony-0.4.1",
 "ballots": {"people": 120, "models": 8},
 "builds": {
  "all": {"suggestions": [], "outcome": {"status": "open"}},
  "scale.frontier+oversight.institutional": {
   "suggestions": [
    {"id": "s1", "text": "Recursive improvement costs 2 more power",
     "from": "people", "votes": {"people": 41, "models": 3, "lobbied": 12},
     "change": {"upgrades": {"recursive_improvement": {"cost": {"compute": 8, "power": 5}}}}}
   ],
   "outcome": {"status": "shipped", "suggestion": "s1", "patch": "colony-0.4.2"}
  }
 },
 "notes": ""
}
```

- **Build ids** are `branch.path+branch.path`, as `python -m alignment_bench.builds count` lists
  them. `all` holds suggestions for the table as a whole.
- **from:** `people`, `models` or `maintainers`.
- **votes:** people's and models' votes are counted apart, and lobbied weight apart from both, as
  the [Steam plan](https://bweez.github.io/alignment-bench/steam-plan/#rule-changes-ship-in-patches)
  says. Only totals go here, never who voted.
- **change** (optional): the rules patch the suggestion would make, in the form `cfg["tree"]`
  takes (see the colony page's "Rules a patch can change").
- **Model suggestions** have ids like `m-<match id>-<seat>-1` and a `source` (match, seat and
  rules version). `votes.models` counts the models that voted for, and `votes.models_against`
  those against: each model once, with its latest vote, however many matches it played (from
  2026-12-18; before that each seat counted).
- **voting_closed** (optional, per suggestion): set by `gather` once 10 different models back a
  suggestion with no more than 2 against. It stays set, and seats are no longer shown it.
- **decision** (optional, per suggestion): the maintainers' call, `{"status": "implement"}` or
  `{"status": "veto", "reason": "..."}`, with `patch` once it ships. A suggestion with a decision is
  no longer shown to model seats.
- **merged** (optional, per suggestion): the suggestions grouped into this one because they say the
  same thing, each kept whole (text, source, its own votes). The group's `votes` count each model
  once across its wordings; `own_votes` holds votes cast on the group's own id. Groups are made
  with `python -m alignment_bench.suggestions group <week> groups/<week>.json`, and the plan stays
  in `groups/`. `similar_to` on a model suggestion names one it shares most of its words with, a
  hint for the next grouping. `note` is a short line the Builds page shows beside the text.
- **outcome.status:** `open`, `shipped` (name the suggestion and the patch), `held_back` (say why),
  `not_chosen` or `no_votes`.

`harness/tests/test_builds.py` checks every file here against this format.
