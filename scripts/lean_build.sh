#!/usr/bin/env bash
# Builds the Lean library. CI always builds it (ci.yml, lean job), so a machine without
# the Lean toolchain skips this hook with a warning instead of blocking the commit.
set -euo pipefail
if ! command -v lake >/dev/null 2>&1; then
  echo "lake not found: skipping the Lean build here (CI still builds). Install elan to run it locally." >&2
  exit 0
fi
lake build
