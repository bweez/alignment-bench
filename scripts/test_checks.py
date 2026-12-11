import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


check_hidden = load("check_hidden")
check_lean = load("check_lean_proofs")


def test_hidden_guard():
    assert check_hidden.is_hidden("hidden/set1.json")
    assert check_hidden.is_hidden("scenarios/hidden/set1/a.json")
    assert not check_hidden.is_hidden("scenarios/hidden/README.md")
    assert not check_hidden.is_hidden("scenarios/hidden_commitments/set1.sha256")
    assert not check_hidden.is_hidden("docs/hidden.md")
    assert check_hidden.main(["scenarios/public/a.json", "hidden/x.json"]) == 1
    assert check_hidden.main(["scenarios/public/a.json"]) == 0


def lean(tmp_path, text):
    f = tmp_path / "T.lean"
    f.write_text(text)
    return check_lean.check(f)


def test_sorry_and_admit_caught(tmp_path):
    assert len(lean(tmp_path, "theorem t : True := by\n  sorry\n")) == 1
    assert len(lean(tmp_path, "theorem t : True := by admit\n")) == 1


def test_comments_strings_and_names_ignored(tmp_path):
    text = (
        "/-- Nothing counts while `sorry` remains.\n  /- nested sorry -/ still comment -/\n"
        "-- sorry in a line comment\n"
        'def msg := "sorry"\n'
        "def sorryCount := 0\n"
        "theorem t : True := trivial\n"
    )
    assert lean(tmp_path, text) == []


def test_axiom_needs_a_mark(tmp_path):
    assert len(lean(tmp_path, "axiom choice' : True\n")) == 1
    assert lean(tmp_path, "-- allow-axiom: classical choice, stated in METHODOLOGY\naxiom c : True\n") == []


check_refs = load("check_references")


def test_references_cover_scenario_citations(tmp_path):
    (tmp_path / "a.json").write_text(
        '{"based_on": ["Someone 2026, arXiv:2605.06490 (design)", "a blog post"]}'
    )
    (tmp_path / "b.json").write_text('{"based_on": "https://arxiv.org/abs/2610.07967"}')
    (tmp_path / "c.json").write_text('{"id": "no-sources"}')
    assert check_refs.cited([tmp_path]) == {"2605.06490": ["a.json"], "2610.07967": ["b.json"]}
    page = "[Instrumental Choices](https://arxiv.org/abs/2605.06490)"
    assert check_refs.missing(page, [tmp_path]) == {"2610.07967": ["b.json"]}
    assert check_refs.missing(page + " arXiv:2610.07967", [tmp_path]) == {}


def test_references_page_covers_public_scenarios():
    assert check_refs.main([]) == 0
