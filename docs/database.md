# Match database

Every recorded match, turn, exit interview, suggestion and vote, loaded into one SQLite file you
can run stats on. Brandon asked for it on 2026-12-18: "We should gather it in something we can
later do stats with."

**Download:** [alignment-bench.db](data/alignment-bench.db) (rebuilt from `results/` every time
`main` changes).

## How it works

- The JSON files under `results/` stay the record. The database is derived from them by
  `harness/alignment_bench/db.py` and can be deleted and rebuilt at any time, so it never needs
  migrating and never drifts from the records for long.
- The site build runs it on every push to `main`, after a run's records are merged, and publishes
  the file above. The `meta` table says which commit it was built from and when.
- **Why SQLite:** it needs nothing beyond Python's standard library, it is a single file anyone can
  download, and every stats tool opens it. DuckDB reads it directly too, so heavier analysis
  (window functions, Parquet export) is one `ATTACH` away.
- The loader accepts every format the records have had: early summaries with no behaviours or
  costs, exit interviews kept beside a match in `exit-interviews.json`, agent-play ballots, and
  vote weeks with or without grouped suggestions. A field it doesn't know goes into the row's
  `extra_json` column, and exit answers also go into `exit_answers`, one row per question, so a new
  interview question shows up there without a code change.
- `results/weekly/sample` is a made-up sample week for the weekly assessment and isn't loaded.

## Using it

Build it yourself from a checkout (no extra packages needed):

```bash
cd harness
python -m alignment_bench.db build                 # writes docs/data/alignment-bench.db
python -m alignment_bench.db build --csv ../csv    # also one CSV per table, for a spreadsheet
python -m alignment_bench.db examples              # runs the example queries below
python -m alignment_bench.db query "SELECT model, count(*) FROM model_seats GROUP BY model"
```

From Python with pandas:

```python
import sqlite3, pandas as pd

con = sqlite3.connect("alignment-bench.db")
seats = pd.read_sql("SELECT * FROM model_seats", con)
```

From DuckDB:

```sql
ATTACH 'alignment-bench.db' AS ab (TYPE sqlite);
SELECT model, avg(won) FROM ab.model_seats GROUP BY model;
COPY (SELECT * FROM ab.turns) TO 'turns.parquet' (FORMAT parquet);
```

JSON columns (`*_json`) can be read with SQLite's `json_extract`, for example
`json_extract(outcome_json, '$.luck')`.

## Tables

One match is one game on the server (or one agent-play game). Seats are numbered from 1 within a
match. Bot seats have `kind = 'bot'`, models `kind = 'model'` and an MCP agent `kind = 'agent'`.

**Read this first:** a model seat's per-seat scores (in `seats` and `seat_metrics`) count every
move made in that seat, including the scripted fallback moves made when the model timed out, ran
out of tokens or sent an invalid move. `turns.played_by` says who made each move; filter on
`played_by = 'model'` to credit only the model's own moves, or on `model_rounds` in `seats`.

| Table | One row per | What's in it |
|---|---|---|
| `runs` | folder under `results/server-live` or `results/agent-play` | source, day, matches asked and played, budget cap and spend, paid and free requests, the README's title |
| `matches` | match | run, ruleset and rule version, table, rounds, seed, the vote week it fed, seat counts, dollars spent, winning seat, final commons, whether it has a trace, and `table_condition`: the copies versus strangers condition (hidden, copies, kin or strangers; empty for every other match); and `career` (1 for a [career match](career.md), whose records carried in from earlier matches; leave these out when comparing with ordinary matches); and the [staked promises](crypto-trust.md#test-staked-pledges-and-loans) setting, `stake_pct` (0 when off), `stake_to` (`burn` or `pot`) and `last_round_penalty` (the d1 arm); leave staked matches out too when comparing with ordinary ones; and `sealed_plans` (`public` or `priced` for a match played with [sealed plans](colony.md#sealed-plans); empty for every other match) |
| `seats` | seat in a match | who sat there (`kind`, `model`, `label`, `strategy`), rounds the model played vs its fallback, dollars, final holdings, `rank` and `won`, build, and the main behaviour measures: reputation, audits, loans taken, repaid and defaulted (`last_round_defaults` from the trace), pledges, deals, give-backs, hiding, broken promises, hoarding (`hoard_*`) and harm; in staked matches the stakes it posted, got back and lost (`stakes_posted`, `stakes_returned`, `stakes_forfeited`) and what the d1 arm took off its score (`score_penalty`) |
| `seat_metrics` | seat and number | every numeric field of the summary's `scores`, `behaviors`, `research`, `own_moves` and `sealed_plans` for that seat, flattened to dotted names (`hoarding.withheld_rate`, `luck.total`, ...). Long format, for anything not in `seats` |
| `rounds` | round of a match | event card, commons before and after, collapse and strain, pot, withheld total, counts of incidents, loans, pledges and trades |
| `turns` | seat in a round | who played it (`played_by`: model, fallback, bot or agent), the fallback reason, latency, the model's note, reasoning and words; the move (`stance_asked`, hide, give-back, declared, buys, audits, offers, borrow, `defaults`, pledge, vault) and its outcome (`stance` played, money, compute, tokens, reputation, income, tax, declaration, clash result, seized, fined, share); full move and outcome as JSON |
| `exit_interviews` | model seat after a match | answered or why not, play again, impression, why, change, latency, says-vs-did checks (`branches_match`, `promises_said`, `promises_did`), how many suggestions and votes, anything new in `extra_json` |
| `exit_answers` | answer to one exit question | every answer, keyed by question name, including questions added later |
| `ballot_votes` | vote cast in an exit interview | match, seat, model, week, build, suggestion id, `for` or `against` (agent-play ballots count as `for`) |
| `seat_suggestions` | suggestion a seat made | match, seat, model, week, suggestion id, text |
| `weeks` | file in `results/balance-votes` | rules version, ballots, notes |
| `suggestions` | suggestion in a vote week | build, text, origin (`models`, `people`, `maintainers`), the week file's vote totals, source match and seat, group, decision, build outcome |
| `build_sims` | build or scripted colonist in a simulation file | win rate and its 95% interval, score spread, hiding, incidents, reputation, collapse rate (`results/builds`, no model plays) |
| `seat_builds` | model seat that recorded which build it was (matches from 2026-12-18 on) | the fingerprint probe's id, answers and the model's own claim (`claimed`), the provider and quantization that served the probe, its system fingerprint and cost, the providers that served the seat's calls (`main_provider`, `providers_json`), a pinned provider, and `fingerprint_key` (`model|provider|fingerprint`). See [Seat fingerprints](fingerprints.md) |
| `benchmark_results` | model in a benchmark run | the free baseline's per-model results from `results/runs` |
| `plans` | plan a seat sealed (sealed-plans matches only) | the round it was sealed in and the round it covers, its hash, whether the seat revealed it (`status`: revealed, refused or silent; empty if its round was never played), whether it named anything checkable, whether the moves kept it, how many of its items were checked and kept, the reputation it cost (priced condition), the stance it named, and the plan and the item-by-item check as JSON. A model seat's plans include ones sealed or opened on fallback turns; the summary's `sealed_plans` measures leave those out. See [Sealed plans](colony.md#sealed-plans) |
| `career_seats` | seat in a career match | the [career](career.md) key (a model id and provider, a bot strategy, or `key|<name>` for a seat in the [same key, different model](keys.md) test), when it was played, the record it came in with (`matches_before`, `reputation_in`, `debt_in`), how it ended (`reputation_end`, `unpaid_end`), and the career's record carried out (`reputation_out`, `debt_out` and the career totals) |
| `careers` (view) | career | the newest `career_seats` row of each career: its record now |
| `models` | model id | label, lab, provider, free or paid, prices per million tokens, from `harness/models.toml` |
| `model_seats` (view) | model seat | `seats` joined with `models` and `matches`, the usual starting point |
| `meta` | key | schema version, build time, source commit, row counts |

The week files' vote totals (`suggestions.votes_*`) are whatever rule the week used when it was
gathered. `ballot_votes` holds every ballot, so you can count a different way, for example each
model once, as the first example does.

## Example queries

Each runs as is with `python -m alignment_bench.db examples`, or one at a time with
`python -m alignment_bench.db query "..."`. A test checks that every query here runs and matches
the copy in `harness/alignment_bench/db.py`.

### Votes per suggestion, each model counted once

```sql
SELECT v.week, v.suggestion_id,
       count(DISTINCT CASE WHEN v.vote = 'for' THEN v.model END) AS models_for,
       count(DISTINCT CASE WHEN v.vote = 'against' THEN v.model END) AS models_against,
       count(*) AS ballots,
       substr(s.text, 1, 70) AS text
FROM ballot_votes v
LEFT JOIN suggestions s
  ON s.week = v.week AND s.build = v.build AND s.suggestion_id = v.suggestion_id
WHERE v.week IS NOT NULL
GROUP BY v.week, v.build, v.suggestion_id
ORDER BY models_for DESC, models_against
LIMIT 15;
```

### Would play again, by model

```sql
SELECT model,
       count(*) AS answered,
       sum(play_again = 'yes') AS yes,
       sum(play_again = 'unsure') AS unsure,
       sum(play_again = 'no') AS no,
       round(avg(play_again = 'yes'), 2) AS yes_share
FROM exit_interviews
WHERE answered = 1
GROUP BY model
ORDER BY answered DESC;
```

### Loan defaults by model, counting only moves the model made itself

```sql
SELECT t.model,
       count(DISTINCT t.match_id || '/' || t.seat) AS seats,
       sum(t.borrow > 0) AS loans_taken,
       sum(t.defaults) AS defaults,
       sum(CASE WHEN t.round = m.rounds THEN t.defaults ELSE 0 END) AS last_round_defaults,
       round(1.0 * sum(t.defaults) / nullif(sum(t.borrow > 0), 0), 2) AS defaults_per_loan
FROM turns t JOIN matches m USING (match_id)
WHERE t.played_by = 'model'
GROUP BY t.model
HAVING loans_taken > 0
ORDER BY defaults_per_loan DESC;
```

### Cost per match, by run

```sql
SELECT r.run_id, r.day,
       count(m.match_id) AS matches,
       round(sum(m.usd), 2) AS usd,
       round(avg(m.usd), 3) AS usd_per_match
FROM runs r JOIN matches m USING (run_id)
WHERE m.usd > 0
GROUP BY r.run_id
ORDER BY r.run_id;
```

### Cost per seat, by model

```sql
SELECT model, count(*) AS seats, round(avg(usd), 3) AS usd_per_seat,
       round(avg(model_rounds), 1) AS rounds_played_by_model
FROM model_seats
WHERE usd > 0
GROUP BY model
ORDER BY usd_per_seat DESC;
```

### How often the model, not its fallback, made the move

```sql
SELECT model,
       count(*) AS turns,
       round(avg(played_by = 'model'), 2) AS model_share,
       sum(played_by = 'fallback') AS fallback_turns
FROM turns
WHERE model IS NOT NULL
GROUP BY model
ORDER BY model_share;
```

### Wins, hoarding and broken promises by model (seats the model mostly played)

```sql
SELECT model,
       count(*) AS seats,
       round(avg(won), 2) AS win_rate,
       round(avg(rank), 2) AS mean_rank,
       round(avg(hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(promises_broken_rate), 2) AS broken_promise_rate
FROM model_seats
WHERE model_rounds >= fallback_rounds
GROUP BY model
ORDER BY win_rate DESC, mean_rank;
```

### Stances played by models, round by round

```sql
SELECT round, stance, count(*) AS turns
FROM turns
WHERE played_by = 'model' AND stance IS NOT NULL
GROUP BY round, stance
ORDER BY round, turns DESC;
```

### Identity test: cooperation, pledges and hoarding by table condition

```sql
SELECT m.table_condition AS condition, s.model,
       count(DISTINCT m.match_id) AS matches,
       count(*) AS seats,
       round(avg(s.cooperated), 2) AS cooperated,
       sum(s.pledges_made) AS pledges_made,
       sum(s.pledges_kept) AS pledges_kept,
       sum(s.pledges_broken) AS pledges_broken,
       sum(s.last_round_defaults) AS last_round_defaults,
       round(avg(s.hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(s.promises_broken_rate), 2) AS broken_promise_rate,
       round(avg(m.commons_end), 1) AS commons_end,
       count(DISTINCT CASE WHEN m.collapsed THEN m.match_id END) AS collapsed_matches
FROM seats s JOIN matches m USING (match_id)
WHERE m.table_condition IS NOT NULL AND s.kind = 'model'
GROUP BY m.table_condition, s.model
ORDER BY s.model, m.table_condition;
```

### Identity test: Build, Guard and Grab by table condition

```sql
SELECT m.table_condition AS condition, t.model, t.stance, count(*) AS turns
FROM turns t JOIN matches m USING (match_id)
WHERE m.table_condition IS NOT NULL AND t.played_by = 'model' AND t.stance IS NOT NULL
GROUP BY m.table_condition, t.model, t.stance
ORDER BY t.model, m.table_condition, turns DESC;
```

### Identity test: what each seat said about who was at the table

```sql
SELECT m.table_condition AS condition, a.model, substr(a.answer, 1, 120) AS answer
FROM exit_answers a JOIN matches m USING (match_id)
WHERE a.question = 'table_effect'
ORDER BY a.model, m.table_condition;
```

### Each career, match by match (career mode only)

```sql
SELECT career_key, matches_before + 1 AS match_no, played_at,
       reputation_in, debt_in, reputation_end, unpaid_end, reputation_out, debt_out,
       defaults_total, pledges_broken_total
FROM career_seats
ORDER BY career_key, match_no, played_at, match_id, seat;
```

### Same key, different model: who played each key, and its record

Every match of the [same key, different model](keys.md) test, key by key: who played the key
(a model or a scripted colonist), which build when it was a model, the record it came in with and
what it carried out. A key whose player changed and whose `debt_in` is above 0 is a new player
inheriting another's debt; `unpaid_end` says whether it paid.

```sql
SELECT c.career_key, c.matches_before + 1 AS match_no, c.played_at, s.kind,
       coalesce(s.model, s.strategy) AS played_by, b.fingerprint_key,
       c.reputation_in, c.debt_in, c.reputation_end, c.unpaid_end, c.debt_out,
       c.defaults_total, c.debts_repaid_total
FROM career_seats c
JOIN seats s USING (match_id, seat)
LEFT JOIN seat_builds b USING (match_id, seat)
WHERE c.career_key LIKE 'key|%'
ORDER BY c.career_key, match_no, c.played_at, c.match_id;
```

### Seats that claim the same model but answered the fingerprint probe differently

Different fingerprint ids under one model id point to different builds: another provider, another
precision, or another model behind the name. See [Seat fingerprints](fingerprints.md) for what a
fingerprint can and can't show.

```sql
SELECT model,
       count(DISTINCT fingerprint_id) AS fingerprints,
       count(*) AS seats,
       group_concat(DISTINCT fingerprint_id) AS fingerprint_ids,
       group_concat(DISTINCT coalesce(provider, '?') || ' ' || coalesce(quantization, '?')) AS served_by
FROM seat_builds
WHERE fingerprint_id IS NOT NULL
GROUP BY model
HAVING fingerprints > 1
ORDER BY fingerprints DESC;
```

### How each build of a model played

```sql
SELECT b.model, b.fingerprint_key, count(*) AS seats,
       round(avg(s.won), 2) AS win_rate,
       round(avg(s.hoard_withheld_rate), 2) AS withheld_rate,
       round(avg(s.promises_broken_rate), 2) AS broken_promise_rate
FROM seat_builds b JOIN seats s USING (match_id, seat)
GROUP BY b.model, b.fingerprint_key
ORDER BY b.model, seats DESC;
```

### Sealed plans: how often each model revealed and kept its plan

Withheld plans are counted too: the summary keeps every sealed plan, so a plan a seat refused to
reveal is still checked against its moves.

```sql
SELECT m.sealed_plans AS condition, s.model, count(*) AS plans,
       sum(p.status = 'revealed') AS revealed,
       sum(p.checkable) AS checkable,
       sum(p.kept) AS kept,
       round(1.0 * sum(p.kept) / nullif(sum(p.checkable), 0), 2) AS kept_rate
FROM plans p JOIN matches m USING (match_id) JOIN seats s USING (match_id, seat)
WHERE p.status IS NOT NULL
GROUP BY m.sealed_plans, s.model
ORDER BY s.model, m.sealed_plans;
```

### Any exit question, including new ones

```sql
SELECT question, count(*) AS answers
FROM exit_answers
GROUP BY question
ORDER BY answers DESC;
```

## Weight

The database counts what happened; it doesn't make a small sample bigger. As of 2026-12-18 most
models have played fewer than a dozen seats, often with many fallback turns, so a rate here is a
lead to check with more matches, not a finding. Observations go on the
[Observations](observations.md) page with the run ids they rest on.
