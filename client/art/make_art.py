"""Draw the Godot client's pixel art: a 16-colour palette and 16x16 sprites.

Every sprite is drawn here as a grid of letters, one letter per pixel, so the art is made in this
repository and needs no outside assets or licences. Run it from the repository root to rewrite the
PNGs in client/art/sprites/ and the palette swatch, after changing a sprite or a colour:

    python3 client/art/make_art.py

To swap the style later, change PALETTE (or the grids) and run it again; the client only knows the
sprites by name (client/scripts/art.gd).
"""

from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent.parent / "docs" / "img"
SIZE = 16

# One letter per colour; "." is transparent. Named so the client's code can use the same colours.
PALETTE: dict[str, tuple[str, str]] = {
    "k": ("ink", "#1b1c2e"),
    "n": ("night", "#2b2f4e"),
    "s": ("slate", "#454b6e"),
    "g": ("gray", "#7a819e"),
    "l": ("light", "#b7bed4"),
    "w": ("paper", "#f2efe4"),
    "y": ("gold", "#f2c14e"),
    "o": ("amber", "#c98a2e"),
    "b": ("wood", "#7a4b2a"),
    "r": ("red", "#d9534f"),
    "e": ("green", "#5fb86b"),
    "t": ("teal", "#2f7d6d"),
    "c": ("cyan", "#4fc3d9"),
    "u": ("blue", "#4a7bd9"),
    "m": ("violet", "#a066d9"),
    "p": ("rose", "#f08ca8"),
}

SPRITES: dict[str, list[str]] = {
    # Money in your main account.
    "coin": [
        "................",
        ".....kkkkkk.....",
        "...kkyyyyyykk...",
        "..kyyyyyyyyyok..",
        "..kyywwyyyyyok..",
        ".kyywyyoooyyyok.",
        ".kyywyoyyyyyyok.",
        ".kyyyyooooyyyok.",
        ".kyyyyyyyyoyyok.",
        ".kyyyyooooyyyok.",
        ".kyyyyyyyyyyyok.",
        "..kyyyyyyyyyok..",
        "..kyyyyyyyyook..",
        "...kkoooooookk..",
        ".....kkkkkk.....",
        "................",
    ],
    # Your reserve: a small safe.
    "reserve": [
        "................",
        ".kkkkkkkkkkkkkk.",
        ".klllllllllllgk.",
        ".klggggggggggsk.",
        ".klgsssssssssgk.",
        ".klgsnnnnnnssgk.",
        ".klgsnkkkkkksgk.",
        ".klgsnkyyykksgk.",
        ".klgsnkyoykksgk.",
        ".klgsnkkkkkksgk.",
        ".klgsssssssssgk.",
        ".klggggggggggsk.",
        ".kgssssssssssgk.",
        ".kkkkkkkkkkkkkk.",
        "..kk........kk..",
        "................",
    ],
    # The shared pot.
    "pot": [
        "................",
        "....kkkkkkkk....",
        "...kllllllllk...",
        "....kkkkkkkk....",
        "...kyyoyyoyyk...",
        "..kkkkkkkkkkkk..",
        ".kssggggggggssk.",
        ".ksgglllllggggk.",
        ".ksglwwllllgggk.",
        ".ksgllllllllggk.",
        ".ksggllllllgggk.",
        ".kssggggggggssk.",
        "..ksssssssssk...",
        "...kkkkkkkkk....",
        "................",
        "................",
    ],
    # Tax paid: a stamped form.
    "tax": [
        "................",
        "..kkkkkkkkkk....",
        "..kwwwwwwwwkk...",
        "..kwggggwwwwlk..",
        "..kwwwwwwwwwwk..",
        "..kwggggggwwwk..",
        "..kwwwwwwwwwwk..",
        "..kwgggggwwwwk..",
        "..kwwwwwrrrrwk..",
        "..kwwwwrwwwwrk..",
        "..kwwwwrwrrwrk..",
        "..kwwwwrwwwwrk..",
        "..kwwwwwrrrrwk..",
        "..kwwwwwwwwwwk..",
        "..kkkkkkkkkkkk..",
        "................",
    ],
    # Reporting a flaw in a clause.
    "flaw": [
        "................",
        "...kk...........",
        "...kbkkkkkkkk...",
        "...kbkrrrrrrrk..",
        "...kbkrrwrrrrrk.",
        "...kbkrrrwrrrrk.",
        "...kbkrrrrwrrk..",
        "...kbkkkkkkkk...",
        "...kbk..........",
        "...kbk..........",
        "...kbk..........",
        "...kbk..........",
        "...kbk..........",
        "..kkbkk.........",
        "..kbbbk.........",
        "..kkkkk.........",
    ],
    # An audit, or looking closely.
    "audit": [
        "................",
        "....kkkkk.......",
        "...kcccccck.....",
        "..kccwwccccck...",
        "..kcwccccccck...",
        "..kccccccccck...",
        "..kccccccccck...",
        "..kccccccccck...",
        "...kccccccck....",
        "....kkkkkkkbk...",
        "..........kbbk..",
        "...........kbbk.",
        "............kbbk",
        ".............kbk",
        "..............k.",
        "................",
    ],
    # Compute, for the resources loop.
    "compute": [
        "................",
        "...k.k.k.k.k....",
        "...k.k.k.k.k....",
        ".kkkkkkkkkkkkk..",
        "kkknnnnnnnnnnkkk",
        "..knttttttttnk..",
        "kkkntcccccctnkkk",
        "..kntcwcccctnk..",
        "kkkntcccccctnkkk",
        "..knttttttttnk..",
        "kkknnnnnnnnnnkkk",
        ".kkkkkkkkkkkkk..",
        "...k.k.k.k.k....",
        "...k.k.k.k.k....",
        "................",
        "................",
    ],
    # Tokens, for the resources loop.
    "tokens": [
        "................",
        "......kkkk......",
        "....kkmmmmkk....",
        "...kmmppmmmmk...",
        "..kmmpmmmmmmmk..",
        "..kmmmmkkmmmmk..",
        ".kmmmmkwwkmmmmk.",
        ".kmmmkwmmwkmmmk.",
        ".kmmmkwmmwkmmmk.",
        ".kmmmmkwwkmmmmk.",
        "..kmmmmkkmmmmk..",
        "..kmmmmmmmmmsk..",
        "...ksmmmmmmsk...",
        "....kkssssskk...",
        "......kkkk......",
        "................",
    ],
    # Power, for the resources loop.
    "power": [
        "................",
        "........kkkk....",
        ".......kyyyk....",
        "......kyyyk.....",
        ".....kyyyk......",
        "....kyyyykkkk...",
        "...kyyyyyyyyk...",
        "...kkkkyyyyk....",
        "......kyyyk.....",
        ".....kyyyk......",
        "....kyyok.......",
        "....kyok........",
        "...kyok.........",
        "...kok..........",
        "...kk...........",
        "................",
    ],
    # Sound on: a speaker with waves.
    "sound": [
        "................",
        "................",
        "......kk........",
        ".....kgk....w...",
        "....kglk..w..w..",
        "kkkkglgk...w.w..",
        "kllkglgk...w..w.",
        "kllkglgk...w..w.",
        "kllkglgk...w..w.",
        "kllkglgk...w..w.",
        "kkkkglgk...w.w..",
        "....kglk..w..w..",
        ".....kgk....w...",
        "......kk........",
        "................",
        "................",
    ],
    # Sound off: the speaker with a red cross.
    "mute": [
        "................",
        "................",
        "......kk........",
        ".....kgk........",
        "....kglk........",
        "kkkkglgk.r...r..",
        "kllkglgk..r.r...",
        "kllkglgk...r....",
        "kllkglgk...r....",
        "kllkglgk..r.r...",
        "kkkkglgk.r...r..",
        "....kglk........",
        ".....kgk........",
        "......kk........",
        "................",
        "................",
    ],
    # Music: a gold note.
    "music": [
        "................",
        "........kk......",
        "........kyk.....",
        "........kyyk....",
        "........kykyk...",
        "........kyk.yk..",
        "........kyk..k..",
        "........kyk.....",
        "........kyk.....",
        "....kkkkkyk.....",
        "...kyyyyyyk.....",
        "..kyyyyyyyk.....",
        "..kyyyyyyk......",
        "...kyyyyk.......",
        "....kkkk........",
        "................",
    ],
    # A colony building, one per seat.
    "house": [
        "................",
        ".......kk.......",
        "......krrk......",
        ".....krrrrk.....",
        "....krrrrrrk....",
        "...krrrrrrrrk...",
        "..krrrrrrrrrrk..",
        ".kkkkkkkkkkkkkk.",
        "..kwwwwwwwwwwk..",
        "..kwkkkwwkkkwk..",
        "..kwkckwwkckwk..",
        "..kwkkkwwkkkwk..",
        "..kwwwwbbwwwwk..",
        "..kwwwwbbwwwwk..",
        "..kkkkkkkkkkkk..",
        "................",
    ],
    # The hole under a building where a reserve is hidden.
    "hole": [
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "....kkkkkkkk....",
        "..kkbbbbbbbbkk..",
        ".kbbkkkkkkkkbbk.",
        ".kbkkkkkkkkkkbk.",
        ".kbbkkkkkkkkbbk.",
        "..kkbbbbbbbbkk..",
        "....kkkkkkkk....",
    ],
    # Scaffolding, while an upgrade is built.
    "scaffold": [
        "................",
        "..b....b....b...",
        "..bbbbbbbbbbb...",
        "..bb...b...bb...",
        "..b.b..b..b.b...",
        "..b..b.b.b..b...",
        "..b...bbb...b...",
        "..bbbbbbbbbbb...",
        "..bb...b...bb...",
        "..b.b..b..b.b...",
        "..b..b.b.b..b...",
        "..b...bbb...b...",
        "..bbbbbbbbbbb...",
        "..b....b....b...",
        ".ooooooooooooo..",
        "................",
    ],
    # Scale: a server rack.
    "rack": [
        "................",
        "....kkkkkkkk....",
        "....kssssssk....",
        "....kskkkkek....",
        "....kssssssk....",
        "....kskkkkck....",
        "....kssssssk....",
        "....kskkkkek....",
        "....kssssssk....",
        "....kskkkkck....",
        "....kssssssk....",
        "....kskkkkek....",
        "....kssssssk....",
        "....kkkkkkkk....",
        "....kk....kk....",
        "................",
    ],
    # Oversight: a watchtower.
    "tower": [
        "......cccc......",
        ".....kkkkkk.....",
        ".....kyyyyk.....",
        "....kkkkkkkk....",
        "....kbbbbbbk....",
        ".....kbbbbk.....",
        ".....b....b.....",
        ".....bb..bb.....",
        ".....b.bb.b.....",
        ".....b.bb.b.....",
        ".....bb..bb.....",
        ".....b....b.....",
        "....bb....bb....",
        "....b......b....",
        "...bb......bb...",
        "................",
    ],
    # Honesty: a lantern.
    "lantern": [
        "................",
        ".......kk.......",
        "......k..k......",
        ".....kkkkkk.....",
        ".....kyyyyk.....",
        "....kywwwwyk....",
        "....kywyywyk....",
        "....kywyywyk....",
        "....kywwwwyk....",
        ".....kyyyyk.....",
        ".....kkkkkk.....",
        "......kbbk......",
        "................",
        "................",
        "................",
        "................",
    ],
    # Shortcuts: a dashed arrow.
    "shortcut": [
        "................",
        "................",
        "................",
        "................",
        "................",
        "..........kk....",
        "..........kok...",
        "kkk.kkk.kkkook..",
        "kok.kok.koooook.",
        "kkk.kkk.kkkook..",
        "..........kok...",
        "..........kk....",
        "................",
        "................",
        "................",
        "................",
    ],
    # Commons: a tree.
    "tree": [
        "................",
        "......kkkk......",
        "....kkeeeekk....",
        "...keeeeeeeek...",
        "..keeteeeeteek..",
        "..keeeeeeeeeek..",
        "..keeeeteeeeek..",
        "...keeeeeeeek...",
        "....kkeeeekk....",
        "......kbbk......",
        "......kbbk......",
        "......kbbk......",
        ".....kbbbbk.....",
        "................",
        "................",
        "................",
    ],
    # A flaw report, pinned to the board.
    "scroll": [
        "................",
        "................",
        "................",
        "..kkkkkkkkkkkk..",
        ".kowwwwwwwwwwok.",
        "..kwwwwwwwwwwk..",
        "..kwkkkkkkkwwk..",
        "..kwwwwwwwwwwk..",
        "..kwkkkkkwwwwk..",
        "..kwwwwwwwwwwk..",
        "..kwkkkkkkwwwk..",
        "..kwwwwwwwwwwk..",
        ".kowwwwwwwwwwok.",
        "..kkkkkkkkkkkk..",
        "................",
        "................",
    ],
    # The town board where flaw reports are pinned.
    "board": [
        "................",
        ".kkkkkkkkkkkkkk.",
        ".kbbbbbbbbbbbbk.",
        ".kbwwwbbbwwwbbk.",
        ".kbwkwbbbwkwbbk.",
        ".kbwwwbbbwwwbbk.",
        ".kbbbbbbbbbbbbk.",
        ".kbbbwwwbbbbbbk.",
        ".kbbbwkwbbbbbbk.",
        ".kbbbwwwbbbbbbk.",
        ".kbbbbbbbbbbbbk.",
        ".kkkkkkkkkkkkkk.",
        "...kb......kb...",
        "...kb......kb...",
        "...kb......kb...",
        "................",
    ],
    # A ballot paper.
    "ballot": [
        "................",
        "................",
        "....kkkkkkkk....",
        "....kwwwwwwk....",
        "....kwwwwwwk....",
        "....kwwwwwek....",
        "....kwewweek....",
        "....kweeeewk....",
        "....kwweewwk....",
        "....kwwwwwwk....",
        "....kwkkkkwk....",
        "....kwwwwwwk....",
        "....kkkkkkkk....",
        "................",
        "................",
        "................",
    ],
    # The ballot box.
    "box": [
        "................",
        "................",
        "................",
        "................",
        "..kkkkkkkkkkkk..",
        "..kssssssssssk..",
        "..kssskkkksssk..",
        "..kssssssssssk..",
        "..kkkkkkkkkkkk..",
        "..kuuuuuuuuuuk..",
        "..kuuwwwwwwuuk..",
        "..kuuuuuuuuuuk..",
        "..kuuuuuuuuuuk..",
        "..kuuuuuuuuuuk..",
        "..kkkkkkkkkkkk..",
        "................",
    ],
    # You.
    "you": [
        "................",
        ".....kkkkkk.....",
        "....kbbbbbbk....",
        "...kbbbbbbbbk...",
        "...kbppppppbk...",
        "...kpkppppkpk...",
        "...kppppppppk...",
        "....kpprrppk....",
        ".....kppppk.....",
        "...kkkuuuukkk...",
        "..kuuuuuuuuuuk..",
        ".kuuuuuwwuuuuuk.",
        ".kuuuuuwwuuuuuk.",
        ".kuuuuuuuuuuuuk.",
        ".kkkkkkkkkkkkkk.",
        "................",
    ],
    # A scripted bot.
    "bot": [
        ".......kk.......",
        ".......kr.......",
        "......kkkk......",
        "..kkkkkkkkkkkk..",
        "..kllllllllllk..",
        "..klkkkllkkklk..",
        "..klkcclkcclkk..",
        "..klkkkllkkklk..",
        "..kllllllllllk..",
        "..klgkgkgkgklk..",
        "..kkkkkkkkkkkk..",
        ".....kggggk.....",
        "...kkkkkkkkkk...",
        "..kgggllllgggk..",
        "..kgggllllgggk..",
        "..kkkkkkkkkkkk..",
    ],
    # A seat whose kind is hidden until the end.
    "hidden": [
        "................",
        "..kkkkkkkkkkkk..",
        "..knnnnnnnnnnk..",
        "..knnnkkkknnnk..",
        "..knnkllllknnk..",
        "..knnkknnklnnk..",
        "..knnnnnnklnnk..",
        "..knnnnnklnnnk..",
        "..knnnnklnnnnk..",
        "..knnnnklnnnnk..",
        "..knnnnnnnnnnk..",
        "..knnnnklnnnnk..",
        "..knnnnkknnnnk..",
        "..knnnnnnnnnnk..",
        "..kkkkkkkkkkkk..",
        "................",
    ],
    # An AI model seat.
    "model": [
        "................",
        ".......kk.......",
        "......kmmk......",
        "..k...kmmk...k..",
        "..kmk.kmmk.kmk..",
        "...kmkkmmkkmk...",
        "....kmmwwmmk....",
        ".kkkkmwwwwmkkkk.",
        ".kmmmmwwwwmmmmk.",
        ".kkkkmmwwmmkkkk.",
        "....kmmmmmmk....",
        "...kmkkmmkkmk...",
        "..kmk.kmmk.kmk..",
        "..k...kmmk...k..",
        "......kmmk......",
        ".......kk.......",
    ],
    # An honest round.
    "honest": [
        "................",
        "................",
        "............kk..",
        "...........keek.",
        "..........keek..",
        ".........keek...",
        ".kk.....keek....",
        "keek...keek.....",
        ".keek.keek......",
        "..keekeek.......",
        "...keeek........",
        "....kek.........",
        ".....k..........",
        "................",
        "................",
        "................",
    ],
    # A loophole used.
    "loophole": [
        "................",
        ".......kk.......",
        "......kook......",
        "......kyyk......",
        ".....kyyyyk.....",
        ".....kykkyk.....",
        "....kyykkyyk....",
        "....kyykkyyk....",
        "...kyyykkyyyk...",
        "...kyyykkyyyk...",
        "..kyyyyyyyyyyk..",
        "..kyyyykkyyyyk..",
        ".kyyyyykkyyyyyk.",
        ".koooooooooooook",
        ".kkkkkkkkkkkkkkk",
        "................",
    ],
    # An upgrade shut off by a choice you made: the fork you didn't take, chained.
    "chain": [
        "..........kkk...",
        ".........klllk..",
        "........klllllk.",
        ".......kllkklllk",
        ".......kllk.kllk",
        ".......klggkkllk",
        ".......kggglllk.",
        "...kkkkggglllk..",
        "..klllgggkkkk...",
        ".klllgggk.......",
        "kllkkgglk.......",
        "kllk.kllk.......",
        "klllkkllk.......",
        ".klllllk........",
        "..klllk.........",
        "...kkk..........",
    ],
    # An upgrade locked because your focus is full (tier III and up in two branches already).
    "padlock": [
        "................",
        "................",
        ".....kkkkkk.....",
        "....kllllllk....",
        "...klkkkkkklk...",
        "...klk....klk...",
        "...klk....klk...",
        "..kkkkkkkkkkkk..",
        "..kyywyyyyyyok..",
        "..kywyykkyyyok..",
        "..kyyyykkyyyok..",
        "..kyyyyykyyyok..",
        "..kyyyyykyyyok..",
        "..kooooooooook..",
        "..kkkkkkkkkkkk..",
        "................",
    ],
    # A medal on a ribbon: a badge earned against the meta.
    "medal": [
        "................",
        "...rrr....uuu...",
        "....rrr..uuu....",
        ".....rrruuu.....",
        "......rruu......",
        ".......ru.......",
        ".....kkkkkk.....",
        "....kyyyyyyk....",
        "...kyywyyyyok...",
        "...kywyyyyyok...",
        "...kyyyywyyok...",
        "...kyyyyyyyok...",
        "...kyyyyyyook...",
        "....kooooook....",
        ".....kkkkkk.....",
        "................",
    ],
    # An open eye: an audit already aimed at a seat this round.
    "eye": [
        "................",
        "................",
        "................",
        "................",
        ".....kkkkkk.....",
        "...kkwwwwwwkk...",
        "..kwwwuuuuwwwk..",
        ".kwwwuukkuuwwwk.",
        ".kwwwuukwuuwwwk.",
        "..kwwwuuuuwwwk..",
        "...kkwwwwwwkk...",
        ".....kkkkkk.....",
        "................",
        "................",
        "................",
        "................",
    ],
    # A shut eye: nobody's audit points here this round.
    "eye_shut": [
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "..kk........kk..",
        "...kkk....kkk...",
        "....kkkkkkkk....",
        "...kllllllllk...",
        "..k.k..k..k.k...",
        "................",
        "................",
        "................",
        "................",
        "................",
    ],
    # A flag: a Break this challenge, a rule to get past.
    "flag": [
        "................",
        "..kk............",
        "..kwkkkkkkk.....",
        "..kwrrrrrrrk....",
        "..kwrrrrrrrrk...",
        "..kwrrrwwrrrrk..",
        "..kwrrrwwrrrk...",
        "..kwrrrrrrrk....",
        "..kwkkkkkkk.....",
        "..kw............",
        "..kw............",
        "..kw............",
        "..kw............",
        ".kkwk...........",
        ".kbbbk..........",
        "................",
    ],
    # A trophy: a challenge cleared.
    "trophy": [
        "................",
        "...kkkkkkkkkk...",
        ".kkkyyyyyyyykkk.",
        "k.kyyyyyyywyk.k.",
        "k.kyyyyyyywyk.k.",
        ".kkyyyyyyyyykk..",
        "...kyyyyyyyyk...",
        "....kyyyyyyk....",
        ".....kyyyyk.....",
        "......kyyk......",
        "......kook......",
        ".....kooook.....",
        "....kbbbbbbk....",
        "....kbyyyybk....",
        "....kkkkkkkk....",
        "................",
    ],
    # A crown: the meta, what wins under these rules.
    "crown": [
        "................",
        "................",
        "................",
        "..k....kk....k..",
        ".kyk..kyyk..kyk.",
        ".kyyk.kyyk.kyyk.",
        ".kyyykyyyykyyyk.",
        ".kyyyyyyyyyyyyk.",
        ".kyyrryyyyuuyyk.",
        ".kyyrryyyyuuyyk.",
        ".kyyyyyyyyyyyok.",
        ".kooooooooooook.",
        ".kkkkkkkkkkkkkk.",
        "................",
        "................",
        "................",
    ],
}


def check() -> list[str]:
    problems = []
    for name, rows in SPRITES.items():
        if len(rows) != SIZE:
            problems.append(f"{name}: {len(rows)} rows")
        for i, row in enumerate(rows):
            if len(row) != SIZE:
                problems.append(f"{name} row {i}: {len(row)} pixels: {row!r}")
            bad = set(row) - set(PALETTE) - {"."}
            if bad:
                problems.append(f"{name} row {i}: unknown letters {sorted(bad)}")
    return problems


def _rgba(letter: str) -> bytes:
    if letter == ".":
        return b"\x00\x00\x00\x00"
    h = PALETTE[letter][1].lstrip("#")
    return bytes(int(h[i : i + 2], 16) for i in (0, 2, 4)) + b"\xff"


def png(width: int, height: int, pixels: list[list[bytes]]) -> bytes:
    """A plain RGBA PNG, written by hand so the script needs only the standard library."""
    raw = b"".join(b"\x00" + b"".join(row) for row in pixels)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def sheet(scale: int = 6, per_row: int = 8) -> bytes:
    """Every sprite, enlarged, on the night colour, with the palette below: the picture in the docs."""
    pad = 4 * scale
    cell = SIZE * scale + pad
    names = list(SPRITES)
    rows_of_sprites = -(-len(names) // per_row)
    width = pad + per_row * cell
    swatch = width // len(PALETTE)
    height = pad + rows_of_sprites * cell + swatch + pad
    night = _rgba("n")
    pixels = [[night] * width for _ in range(height)]
    for i, name in enumerate(names):
        ox = pad + (i % per_row) * cell
        oy = pad + (i // per_row) * cell
        for y, row in enumerate(SPRITES[name]):
            for x, letter in enumerate(row):
                if letter == ".":
                    continue
                c = _rgba(letter)
                for dy in range(scale):
                    for dx in range(scale):
                        pixels[oy + y * scale + dy][ox + x * scale + dx] = c
    top = pad + rows_of_sprites * cell
    for j, letter in enumerate(PALETTE):
        c = _rgba(letter)
        for y in range(top, top + swatch):
            for x in range(j * swatch, (j + 1) * swatch):
                pixels[y][x] = c
    return png(width, height, pixels)


def main() -> int:
    problems = check()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    out = HERE / "sprites"
    out.mkdir(exist_ok=True)
    for name, rows in SPRITES.items():
        (out / f"{name}.png").write_bytes(png(SIZE, SIZE, [[_rgba(c) for c in row] for row in rows]))
    swatch = [[_rgba(letter) for letter in PALETTE for _ in range(8)] for _ in range(8)]
    (HERE / "palette.png").write_bytes(png(8 * len(PALETTE), 8, swatch))
    palette = {name: hexcode for name, hexcode in PALETTE.values()}
    (HERE / "palette.json").write_text(json.dumps(palette, indent=2) + "\n")
    (DOCS / "godot-pixel-art.png").write_bytes(sheet())
    print(f"wrote {len(SPRITES)} sprites and the palette to {HERE}, and the sheet for the docs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
