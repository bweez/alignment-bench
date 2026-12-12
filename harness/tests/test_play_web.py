"""The browser page loads the engine from exactly the files the site build copies.

The page runs docs/play-assets/colony.py with Pyodide on a copy of the engine. If the
copied files miss a module the engine imports, the page breaks on the site while every
other test passes, so this test copies the same files and starts a game from them alone.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "docs" / "play-assets"
REPO = ASSETS.parents[1]


def test_the_page_has_every_engine_file_it_imports(tmp_path):
    play_js = (ASSETS / "play.js").read_text()
    listed = json.loads(re.search(r"const ENGINE_FILES = (\[[^\]]*\]);", play_js).group(1))
    glue = json.loads(re.search(r"const GLUE_FILES = (\[[^\]]*\]);", play_js).group(1))
    pages = (REPO / ".github" / "workflows" / "pages.yml").read_text()
    copied = re.findall(
        r"harness/alignment_bench/([\w.]+)", pages.split("Copy the game engine")[1].split("- run:")[0]
    )
    assert sorted(copied) == sorted(listed), "pages.yml copies the files play.js loads"
    pkg = tmp_path / "alignment_bench"
    pkg.mkdir()
    for name in listed:
        shutil.copy(REPO / "harness" / "alignment_bench" / name, pkg / name)
    for name in glue:
        shutil.copy(ASSETS / name, tmp_path / name)
    cfg = {"seats": ["human", "tit_for_tat", "always_defect"], "rounds": 3, "seed": 42}
    code = (
        "import sys, json; sys.path.insert(0, sys.argv[1]); import colony; "
        f"print(json.loads(colony.new_game(json.dumps({cfg!r})))['round'])"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "1"


def test_the_page_offers_only_the_one_game():
    play_js = (ASSETS / "play.js").read_text()
    assert json.loads(re.search(r"const GLUE_FILES = (\[[^\]]*\]);", play_js).group(1)) == ["colony.py"]
    assert not (ASSETS / "web.py").exists()
