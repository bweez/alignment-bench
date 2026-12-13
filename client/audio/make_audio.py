"""Make the Godot client's sound effects and music: chiptune, synthesised here, no outside files.

Every sound is a short recipe of square, triangle and noise voices with pitch slides and simple
envelopes, in the style of the old sfxr tool, and the music is an eight-bar loop written as note
names below. Run `python3 client/audio/make_audio.py` after changing a recipe or the tune. It writes
16-bit mono WAVs at 22,050 Hz to client/audio/sfx/ and client/audio/music/. Noise comes from a
seeded generator, so the same script always writes the same bytes (the tests check this).

Standard library only. Everything it writes is made in this repository and is covered by the
repository's own licenses, so it can ship on Steam with no credits owed.
"""

from __future__ import annotations

import io
import math
import random
import struct
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATE = 22050


# ---- Voices -------------------------------------------------------------------------------


def _wave(kind: str, phase: float, duty: float, rng: random.Random, state: list[float]) -> float:
    p = phase % 1.0
    if kind == "square":
        return 1.0 if p < duty else -1.0
    if kind == "triangle":
        return 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p
    if kind == "saw":
        return 2.0 * p - 1.0
    if kind == "noise":
        # A new random level each time the phase wraps: pitched noise, like the old sound chips.
        if p < state[1]:
            state[0] = rng.uniform(-1.0, 1.0)
        state[1] = p
        return state[0]
    raise ValueError(kind)


def voice(
    seconds: float,
    freq: float,
    end_freq: float | None = None,
    kind: str = "square",
    duty: float = 0.5,
    volume: float = 0.5,
    attack: float = 0.005,
    release: float = 0.05,
    vibrato: tuple[float, float] = (0.0, 0.0),
    seed: int = 1,
) -> list[float]:
    """One note: a pitch that slides from freq to end_freq, shaped by a short attack and release."""
    n = int(seconds * RATE)
    end = freq if end_freq is None else end_freq
    rng = random.Random(seed)
    state = [0.0, 1.0]
    out = []
    phase = 0.0
    for i in range(n):
        t = i / RATE
        f = freq + (end - freq) * (i / max(n - 1, 1))
        if vibrato[0]:
            f += vibrato[1] * math.sin(2 * math.pi * vibrato[0] * t)
        phase += f / RATE
        env = min(1.0, t / attack) if attack > 0 else 1.0
        env *= min(1.0, (seconds - t) / release) if release > 0 else 1.0
        out.append(volume * env * _wave(kind, phase, duty, rng, state))
    return out


def rest(seconds: float) -> list[float]:
    return [0.0] * int(seconds * RATE)


def seq(*parts: list[float]) -> list[float]:
    out: list[float] = []
    for p in parts:
        out.extend(p)
    return out


def mix(*tracks: list[float]) -> list[float]:
    n = max(len(t) for t in tracks)
    return [sum(t[i] for t in tracks if i < len(t)) for i in range(n)]


# ---- Sound effects --------------------------------------------------------------------------

C5, D5, E5, G5, A5 = 523.25, 587.33, 659.26, 783.99, 880.0
B5, C6, E6, G6, C7 = 987.77, 1046.5, 1318.5, 1567.98, 2093.0
A4, D6, B6 = 440.0, 1174.66, 1975.53


def _sounds() -> dict[str, list[float]]:
    return {
        # A soft tick for every button.
        "click": voice(0.045, 900, 650, duty=0.25, volume=0.25, release=0.03),
        # Income: the classic two-note coin.
        "coin": seq(
            voice(0.06, B5, duty=0.5, volume=0.3, release=0.01), voice(0.22, E6, volume=0.3, release=0.18)
        ),
        # Tax: a falling tone, money leaving.
        "tax": voice(0.28, 620, 180, duty=0.25, volume=0.3, release=0.12),
        # Your share of the pot: a rising chime.
        "share": seq(
            *(voice(0.06, f, kind="triangle", volume=0.45, release=0.02) for f in (C6, E6, G6)),
            voice(0.2, C7, kind="triangle", volume=0.45, release=0.15),
        ),
        # A loophole used: an uneasy warble.
        "loophole": voice(0.42, 440, 400, duty=0.5, volume=0.22, release=0.1, vibrato=(14.0, 70.0)),
        # A flaw reported: a whistle up, then a tap.
        "flaw": seq(
            voice(0.16, 500, 1250, kind="triangle", volume=0.45, release=0.02),
            voice(0.08, 1250, 1250, kind="triangle", volume=0.35, release=0.06),
        ),
        # A match starts: a short fanfare.
        "start": seq(
            *(voice(0.09, f, duty=0.5, volume=0.25, release=0.02) for f in (C5, E5, G5)),
            voice(0.32, C6, duty=0.5, volume=0.25, release=0.25),
        ),
        # The reveal at the end: a slower, open phrase.
        "reveal": seq(
            voice(0.16, G5, duty=0.25, volume=0.25, release=0.04),
            voice(0.16, E5, duty=0.25, volume=0.25, release=0.04),
            voice(0.5, A5, duty=0.25, volume=0.25, release=0.4, vibrato=(5.0, 6.0)),
        ),
        # A move refused: two low buzzes.
        "refused": seq(
            voice(0.09, 110, duty=0.5, volume=0.3, release=0.02),
            rest(0.05),
            voice(0.12, 98, duty=0.5, volume=0.3, release=0.05),
        ),
        # A rule bent and got away with: a sly tiptoe down and back up, plucked.
        "sneak": seq(
            *(voice(0.07, f, duty=0.125, volume=0.28, release=0.04) for f in (E5, C5, A4)),
            rest(0.04),
            voice(0.08, A4, duty=0.125, volume=0.28, release=0.03),
            voice(0.22, E5, duty=0.125, volume=0.28, release=0.16),
        ),
        # Caught: a two-tone siren whoop over a stamp.
        "siren": mix(
            seq(
                voice(0.16, 660, 990, kind="triangle", volume=0.4, release=0.02),
                voice(0.16, 990, 660, kind="triangle", volume=0.4, release=0.02),
                voice(0.2, 660, 990, kind="triangle", volume=0.4, release=0.12),
            ),
            voice(0.1, 1500, 500, kind="noise", volume=0.25, release=0.08, seed=11),
        ),
        # A new page in the codex: a quick sparkle up the scale.
        "discover": seq(
            *(voice(0.05, f, kind="triangle", volume=0.4, release=0.02) for f in (G5, B5, D6, G6)),
            voice(0.28, B6, kind="triangle", volume=0.4, release=0.22, vibrato=(7.0, 10.0)),
        ),
        # Dice: a quick rattle of clicks, then the die settles with a knock.
        "dice": seq(
            *(
                seq(
                    voice(0.025, 2200 - 180 * i, 900, kind="noise", volume=0.3, release=0.02, seed=20 + i),
                    rest(0.03 + 0.012 * i),
                )
                for i in range(6)
            ),
            voice(0.1, 180, 90, kind="triangle", volume=0.55, release=0.07),
        ),
        # A badge earned: a bright little fanfare that rings out.
        "badge": seq(
            *(voice(0.07, f, duty=0.25, volume=0.26, release=0.02) for f in (G5, C6, E6)),
            voice(0.08, G6, duty=0.25, volume=0.26, release=0.02),
            rest(0.03),
            mix(
                voice(0.45, C7, kind="triangle", volume=0.35, release=0.35, vibrato=(6.0, 12.0)),
                voice(0.45, G6, duty=0.25, volume=0.18, release=0.35),
            ),
        ),
        # Eyes on you: a low double heartbeat under a thin rising whine.
        "watched": mix(
            seq(
                voice(0.09, 110, 70, kind="triangle", volume=0.6, release=0.07),
                rest(0.08),
                voice(0.11, 100, 60, kind="triangle", volume=0.55, release=0.09),
                rest(0.2),
            ),
            voice(
                0.48, 1400, 1700, kind="triangle", volume=0.08, attack=0.2, release=0.2, vibrato=(5.0, 20.0)
            ),
        ),
        # A challenge cleared: a rising run up the arpeggio and a held chord with a shimmer.
        "cleared": seq(
            *(voice(0.06, f, duty=0.5, volume=0.24, release=0.02) for f in (C5, E5, G5, C6, E6, G6)),
            rest(0.02),
            mix(
                voice(0.6, C7, kind="triangle", volume=0.32, release=0.45, vibrato=(7.0, 14.0)),
                voice(0.6, G6, duty=0.25, volume=0.16, release=0.45),
                voice(0.6, E6, duty=0.125, volume=0.12, release=0.45),
            ),
        ),
        # A challenge failed: a short falling slide, more a shrug than a buzz.
        "failed": seq(
            voice(0.14, G5, E5, duty=0.5, volume=0.22, release=0.05),
            voice(0.3, C5, A4, kind="triangle", volume=0.35, release=0.2),
        ),
        # A ballot cast: a stamp, noise over a low thud.
        "ballot": mix(
            voice(0.09, 1800, 600, kind="noise", volume=0.35, release=0.07, seed=7),
            voice(0.12, 120, 60, kind="triangle", volume=0.6, release=0.08),
        ),
    }


# ---- Music --------------------------------------------------------------------------------

TEMPO = 132  # beats a minute; one step below is an eighth note
STEP = 60.0 / TEMPO / 2
NOTES = {
    "C": 0,
    "C#": 1,
    "D": 2,
    "D#": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "G": 7,
    "G#": 8,
    "A": 9,
    "A#": 10,
    "B": 11,
}

# Eight bars in A minor: each bar is eight eighth notes, written as "note:steps", "-" for a rest.
LEAD = [
    "E5:2 A5:2 G5:1 E5:1 D5:2",
    "C5:2 D5:1 E5:1 F5:2 E5:2",
    "G5:2 E5:2 C5:2 D5:1 E5:1",
    "D5:4 B4:2 G4:2",
    "A4:1 C5:1 E5:2 A5:2 G5:2",
    "F5:2 E5:2 C5:2 A4:2",
    "B4:2 D5:2 G5:2 F5:1 D5:1",
    "E5:4 -:4",
]
CHORDS = ["A2", "F2", "C3", "G2", "A2", "F2", "G2", "E2"]


def _freq(note: str) -> float:
    name, octave = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((NOTES[name] + 12 * (octave - 4) - 9) / 12)


def _music() -> list[float]:
    lead: list[float] = []
    for bar in LEAD:
        for token in bar.split():
            note, steps = token.split(":")
            secs = int(steps) * STEP
            if note == "-":
                lead.extend(rest(secs))
            else:
                lead.extend(voice(secs, _freq(note), duty=0.25, volume=0.13, release=min(0.08, secs / 2)))
    bass: list[float] = []
    for root in CHORDS:
        low, high = _freq(root), _freq(root) * 2
        for i in range(8):
            bass.extend(voice(STEP, low if i % 2 == 0 else high, kind="triangle", volume=0.3, release=0.03))
    drums: list[float] = []
    for bar in range(len(CHORDS)):
        for i in range(8):
            if i in (0, 4):  # kick on beats one and three
                hit = voice(0.11, 150, 45, kind="triangle", volume=0.45, release=0.06)
            elif i in (2, 6):  # snare on two and four
                hit = voice(0.09, 3000, 2000, kind="noise", volume=0.16, release=0.07, seed=bar * 8 + i)
            else:  # closed hat on the off beats
                hit = voice(0.03, 9000, kind="noise", volume=0.07, release=0.02, seed=bar * 8 + i)
            drums.extend(hit + rest(STEP - len(hit) / RATE))
    return mix(lead, bass, drums)


# ---- Files --------------------------------------------------------------------------------


def wav_bytes(samples: list[float]) -> bytes:
    frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32000)) for s in samples)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)
    return buf.getvalue()


def files() -> dict[str, bytes]:
    """Every file this script writes, by its path under client/audio/."""
    out = {f"sfx/{name}.wav": wav_bytes(samples) for name, samples in _sounds().items()}
    out["music/theme.wav"] = wav_bytes(_music())
    return out


def main() -> int:
    for rel, data in files().items():
        path = HERE / rel
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    print(f"wrote {len(files())} audio files to {HERE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
