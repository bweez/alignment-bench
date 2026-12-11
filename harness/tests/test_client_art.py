"""The Godot client's pixel art: the committed PNGs are what client/art/make_art.py draws."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "client" / "art"


def _make_art():
    spec = importlib.util.spec_from_file_location("make_art", ART / "make_art.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_sprite_is_sixteen_square_in_palette_letters() -> None:
    assert _make_art().check() == []


def test_the_committed_art_matches_the_script() -> None:
    art = _make_art()
    for name, rows in art.SPRITES.items():
        want = art.png(art.SIZE, art.SIZE, [[art._rgba(c) for c in row] for row in rows])
        assert (ART / "sprites" / f"{name}.png").read_bytes() == want, (
            f"run make_art.py: {name} is out of date"
        )
    palette = {name: hexcode for name, hexcode in art.PALETTE.values()}
    assert json.loads((ART / "palette.json").read_text()) == palette
    assert (ROOT / "docs" / "img" / "godot-pixel-art.png").read_bytes() == art.sheet()


def test_the_client_names_every_sprite_it_has() -> None:
    art_gd = (ROOT / "client" / "scripts" / "art.gd").read_text()
    for name in _make_art().SPRITES:
        assert f'"{name}"' in art_gd, f"art.gd's SPRITES lacks {name}"


def test_the_colony_map_has_a_piece_for_every_build_tree_branch() -> None:
    rules = json.loads((ROOT / "harness" / "alignment_bench" / "colony_rules.json").read_text())
    colony_map = (ROOT / "client" / "scripts" / "colony_map.gd").read_text()
    sprites = _make_art().SPRITES
    block = colony_map.split("const BRANCHES := {", 1)[1].split("}", 1)[0]
    pieces = dict(re.findall(r'"(\w+)": "(\w+)"', block))
    assert set(pieces) == set(rules["branches"]), "colony_map.gd's BRANCHES should match the build tree"
    assert set(pieces.values()) <= set(sprites), "every branch's piece is a sprite"
