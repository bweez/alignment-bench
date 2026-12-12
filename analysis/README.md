# analysis

Metrics, confidence intervals, contamination analysis (public vs hidden gap) and plots (PLAN.md §7, workstream G).

Game balance checks, scripted seats only, no models:

- `colony_strategies.py`: build orders on the flat colony tree (rules 0.3.0).
- `deep_tree_balance.py`: each strategy, and two hoarders, in seat 1 at four tables on the deep
  tree (rules 0.4.1, or `--version 0.4.0` for the version before); reports mean score, firsts,
  commons collapses, money withheld, reputation and the builds seen. `python analysis/deep_tree_balance.py --seeds 20`, or `--version 0.3.0
  --rounds 8` for the flat tree. Results are on docs/observations.md.
