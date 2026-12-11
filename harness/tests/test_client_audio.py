"""The Godot client's sound: the committed WAVs are what client/audio/make_audio.py makes."""

from __future__ import annotations

import importlib.util
import io
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "client" / "audio"


def _make_audio():
    spec = importlib.util.spec_from_file_location("make_audio", AUDIO / "make_audio.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_committed_audio_matches_the_script() -> None:
    for rel, data in _make_audio().files().items():
        assert (AUDIO / rel).read_bytes() == data, f"run make_audio.py: {rel} is out of date"


def test_every_file_is_mono_16_bit_at_one_rate() -> None:
    mod = _make_audio()
    for rel, data in mod.files().items():
        with wave.open(io.BytesIO(data)) as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, mod.RATE), rel
            assert w.getnframes() > 0, rel


def test_the_client_names_every_sound_it_has() -> None:
    sound_gd = (ROOT / "client" / "scripts" / "sound.gd").read_text()
    for rel in _make_audio().files():
        if rel.startswith("sfx/"):
            assert f'"{Path(rel).stem}"' in sound_gd, f"sound.gd's SOUNDS lacks {rel}"
