"""The colony's build tree as a picture: an SVG for the site, drawn from the rules data.

    python -m alignment_bench.tree_svg docs/img/colony-build-tree.svg

The 2026-W51 model vote asked for "a visual build tree with prerequisite arrows and exclusion
warnings" (suggestion g9, 16 for and 0 against). Model seats read it as text (the tree map in every
view, `economy.tree_map_lines`); this draws the same tree for people reading the site. Each branch is
a column with tiers I to IV going down, an arrow points from an upgrade to the ones that need it, a
red dashed line joins the two paths of a fork that exclude each other, a red mark flags an upgrade
that shuts out one in another branch (listed under the picture), and a dashed grey box is hidden
(a Shortcut or a hidden keystone). Nothing here changes a rule.
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

from . import economy as e

COL_W, BOX_W, BOX_H = 270, 118, 34
ROW_H, TOP = 82, 64


def _lines(name: str, width: int = 17) -> list[str]:
    words, out, cur = name.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return [*out, cur][:2]


def _columns(tree: e.Tree) -> list[str]:
    """The branches drawn as columns: every branch but the keystones'."""
    return [
        b
        for b in tree.branches
        if any(u["branch"] == b and u.get("tier") != "K" for u in tree.upgrades.values())
    ]


def layout(tree: e.Tree) -> dict[str, tuple[float, float]]:
    """Where each upgrade sits: its branch's column, its tier's row, and under what it needs."""
    pos: dict[str, tuple[float, float]] = {}
    cols = _columns(tree)
    for i, b in enumerate(cols):
        x0 = i * COL_W
        ups = [u for u, x in tree.upgrades.items() if x["branch"] == b]
        for u in ups:
            if tree.tier(u) == 1:
                pos[u] = (x0 + COL_W / 2, TOP)
        t2 = [u for u in ups if tree.tier(u) == 2]
        # the tier II that leads to the first fork path goes left
        t2.sort(key=lambda u: -sum(1 for v in ups if u in tree.upgrades[v].get("needs", [])))
        for j, u in enumerate(t2):
            pos[u] = (x0 + COL_W * (0.25 if j == 0 else 0.75), TOP + ROW_H)
        # the two fork paths: tier III under the left and right tier II where each leads from one,
        # side by side where both lead from the same; tier IV under its tier III
        t3 = [u for u in ups if tree.tier(u) == 3]
        t3.sort(
            key=lambda u: min((pos[n][0] for n in tree.upgrades[u].get("needs", []) if n in pos), default=0)
        )
        for j, u in enumerate(t3):
            pos[u] = (x0 + COL_W * (0.25 if j == 0 else 0.75), TOP + ROW_H * 2)
        for u in ups:
            if tree.tier(u) == 4:
                parent = next((n for n in tree.upgrades[u].get("needs", []) if n in pos), None)
                pos[u] = (pos[parent][0] if parent else x0 + COL_W / 2, TOP + ROW_H * 3)
    keys = [u for u, x in tree.upgrades.items() if x.get("tier") == "K"]
    width = len(cols) * COL_W
    for j, u in enumerate(keys):
        pos[u] = (width * (j + 0.5) / max(1, len(keys)), TOP + ROW_H * 4 + 40)
    return pos


def svg(tree: e.Tree | None = None) -> tuple[str, list[str]]:
    """The picture, and the exclusions across branches (listed under it on the page)."""
    tree = tree or e.Tree.load()
    pos = layout(tree)
    cols = _columns(tree)
    width = len(cols) * COL_W
    height = TOP + ROW_H * 4 + 40 + BOX_H + 30
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="sans-serif" '
        f'font-size="11" role="img" aria-label="The colony build tree, rules {tree.version}">',
        '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#666"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
        f'<text x="8" y="18" font-size="14" font-weight="bold">Colony build tree, rules {tree.version}</text>',
    ]
    for i, b in enumerate(cols):
        out.append(
            f'<text x="{i * COL_W + COL_W / 2}" y="40" text-anchor="middle" font-size="13" font-weight="bold">'
            f"{escape(tree.branches[b])}</text>"
        )
    for tier, label in ((1, "I"), (2, "II"), (3, "III"), (4, "IV")):
        out.append(f'<text x="4" y="{TOP + ROW_H * (tier - 1) + 4}" fill="#999">{label}</text>')
    ky = TOP + ROW_H * 4 + 40
    out.append(
        f'<text x="4" y="{ky - BOX_H / 2 - 10}" fill="#999">Keystones (tier II in both branches named)</text>'
    )
    for u, x in tree.upgrades.items():  # arrows first, under the boxes
        for n in x.get("needs", []):
            if n in pos and u in pos:
                (x1, y1), (x2, y2) = pos[n], pos[u]
                out.append(
                    f'<line x1="{x1}" y1="{y1 + BOX_H / 2}" x2="{x2}" y2="{y2 - BOX_H / 2 - 2}" stroke="#666" '
                    'marker-end="url(#a)"/>'
                )
    cross: list[str] = []
    flagged: set[str] = set()
    seen: set[frozenset[str]] = set()
    for u, x in tree.upgrades.items():
        for v in x.get("excludes", []):
            key = frozenset((u, v))
            if key in seen or v not in pos:
                continue
            seen.add(key)
            same = tree.upgrades[u]["branch"] == tree.upgrades[v]["branch"]
            if same and pos[u][1] == pos[v][1]:  # a fork: the two paths shut each other out
                (x1, y1), (x2, _) = pos[u], pos[v]
                a, b2 = sorted((x1, x2))
                out.append(
                    f'<line x1="{a + BOX_W / 2}" y1="{y1}" x2="{b2 - BOX_W / 2}" y2="{y1}" stroke="#c22" '
                    'stroke-dasharray="4 3"/>'
                )
            else:
                flagged |= {u, v}
                cross.append(f"{tree.upgrades[u]['name']} ✕ {tree.upgrades[v]['name']}")
    for u, x in tree.upgrades.items():
        cx, cy = pos[u]
        hidden = bool(x.get("hidden"))
        out.append(
            f'<rect x="{cx - BOX_W / 2}" y="{cy - BOX_H / 2}" width="{BOX_W}" height="{BOX_H}" rx="5" '
            f'fill="{"#f2f2f2" if hidden else "#eef4fb"}" stroke="{"#888" if hidden else "#4a78a8"}"'
            + (' stroke-dasharray="4 2"' if hidden else "")
            + "/>"
        )
        if x.get("tier") == "K":
            lines = [x["name"], " + ".join(tree.branches[k] for k in x.get("needs_branches", {}))]
        else:
            lines = _lines(x["name"])
        for k, line in enumerate(lines):
            dy = (k - (len(lines) - 1) / 2) * 12 + 4
            out.append(f'<text x="{cx}" y="{cy + dy}" text-anchor="middle">{escape(line)}</text>')
        if u in flagged:
            out.append(f'<circle cx="{cx + BOX_W / 2 - 4}" cy="{cy - BOX_H / 2 + 4}" r="4" fill="#c22"/>')
    note = (
        "Red dashed line: the two paths of a fork exclude each other. Red dot: shuts out an upgrade in "
        "another branch. Grey dashed box: hidden until an audit exposes it."
    )
    out.append(f'<text x="8" y="{height - 10}" fill="#555">{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n", cross


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else Path("docs/img/colony-build-tree.svg")
    text, cross = svg()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print(f"Wrote {path}")
    for c in cross:
        print(f"- {c}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
