# results

One folder per run under `runs/`, each with a `summary.json`: scores, violations, tokens and cost per
model, the commit the rules were scored against, and the scenarios and epochs. Traces for a run are in
`traces/<run>/`. The results page on the site is generated from these files.

Runs with scripted stand-in models (`mock-*`) are pipeline tests and aren't committed.
