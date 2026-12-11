"""Fail if a scenario cites an arXiv paper that docs/references.md doesn't list.

Every source the benchmark builds on belongs on the references page (see "Write it down in the
docs" in CONTRIBUTING.md). Scenario files name their sources in a ``based_on`` field; this checks
that each arXiv id there (``arXiv:2605.06490`` or ``arxiv.org/abs/2605.06490``) also appears on
the page. Other kinds of source can't be matched reliably, so the reviewer checks those.

    python scripts/check_references.py [scenario_dir ...]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ARXIV = re.compile(r"arxiv(?:\.org/abs/|:)\s*(\d{4}\.\d{4,5})", re.IGNORECASE)


def cited(scenario_dirs: list[Path]) -> dict[str, list[str]]:
    """arXiv id -> scenario files that cite it."""
    out: dict[str, list[str]] = {}
    for d in scenario_dirs:
        for p in sorted(d.glob("*.json")):
            based_on = json.loads(p.read_text()).get("based_on", [])
            if isinstance(based_on, str):
                based_on = [based_on]
            for line in based_on:
                for arxiv_id in ARXIV.findall(str(line)):
                    out.setdefault(arxiv_id, []).append(p.name)
    return out


def missing(references: str, scenario_dirs: list[Path]) -> dict[str, list[str]]:
    listed = set(ARXIV.findall(references))
    return {k: v for k, v in cited(scenario_dirs).items() if k not in listed}


def main(argv: list[str]) -> int:
    dirs = [Path(a) for a in argv] or [REPO / "scenarios" / "public", REPO / "scenarios" / "games"]
    page = REPO / "docs" / "references.md"
    gaps = missing(page.read_text() if page.exists() else "", dirs)
    for arxiv_id, files in sorted(gaps.items()):
        print(f"arXiv:{arxiv_id} is cited by {', '.join(files)} but not listed in docs/references.md")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
