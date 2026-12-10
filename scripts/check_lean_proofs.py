"""Fail on proof holes in Lean files: ``sorry``, ``admit``, or an ``axiom`` that isn't marked.

Comments and strings are ignored. An axiom is allowed only when the line before it (or the
same line) carries ``-- allow-axiom: <reason>``, so every assumption is stated on purpose.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HOLE = re.compile(r"(?<![\w.'])(sorry|admit)(?![\w'])")
AXIOM = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable)\s+)*axiom\b")
ALLOW = "allow-axiom:"


def strip_comments_and_strings(text: str) -> list[str]:
    """Return the file's lines with comments and string literals blanked out."""
    out: list[str] = []
    depth = 0  # nesting depth of /- -/ block comments
    for line in text.splitlines():
        buf = []
        i = 0
        in_str = False
        while i < len(line):
            two = line[i : i + 2]
            if depth:
                if two == "/-":
                    depth += 1
                    i += 2
                elif two == "-/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
                continue
            if in_str:
                if line[i] == "\\":
                    i += 2
                    continue
                if line[i] == '"':
                    in_str = False
                i += 1
                continue
            if two == "--":
                break
            if two == "/-":
                depth += 1
                i += 2
                continue
            if line[i] == '"':
                in_str = True
                i += 1
                continue
            buf.append(line[i])
            i += 1
        out.append("".join(buf))
    return out


def check(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8").splitlines()
    code = strip_comments_and_strings(path.read_text(encoding="utf-8"))
    problems = []
    for n, line in enumerate(code, start=1):
        m = HOLE.search(line)
        if m:
            problems.append(f"{path}:{n}: `{m.group(1)}` leaves a proof unfinished")
        if AXIOM.search(line):
            context = raw[n - 1] + (raw[n - 2] if n >= 2 else "")
            if ALLOW not in context:
                problems.append(
                    f"{path}:{n}: new axiom; mark it with `-- {ALLOW} <reason>` if it is intended"
                )
    return problems


def main(paths: list[str]) -> int:
    problems = [p for path in paths for p in check(Path(path))]
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
