from evergreen import novelty
from evergreen.models import Proposal


def tree(root, src, changes=None):
    (root / "src").mkdir(parents=True)
    (root / "src" / "m.py").write_text(src)
    if changes is not None:
        (root / "CHANGES.md").write_text(changes)


def prop(*symbols):
    return Proposal(slug="s", title="t", category="parameter-type", summary="x", symbols=list(symbols))


def test_existing_symbol_is_rejected(tmp_path):
    tree(tmp_path / "base", "def deprecated(): pass\n")
    ok, reasons, ev = novelty.check(prop("deprecated"), tmp_path / "base", None, "src")
    assert not ok and "baseline" in reasons[0] and ev["deprecated"]["where"] == "baseline"


def test_symbol_landed_upstream_is_rejected(tmp_path):
    tree(tmp_path / "base", "x = 1\n")
    tree(tmp_path / "head", "class Duration: pass\n")
    ok, reasons, _ = novelty.check(prop("Duration"), tmp_path / "base", tmp_path / "head", "src")
    assert not ok and "upstream" in reasons[0]


def test_changelog_code_mention_is_rejected_but_prose_is_not(tmp_path):
    tree(tmp_path / "base", "x = 1\n")
    tree(tmp_path / "head", "x = 1\n", "- Added `Duration` type\n")
    assert not novelty.check(prop("Duration"), tmp_path / "base", tmp_path / "head", "src")[0]
    tree(tmp_path / "b2", "x = 1\n")
    tree(tmp_path / "h2", "x = 1\n", "- The duration of the run is shown\n")
    assert novelty.check(prop("Duration"), tmp_path / "b2", tmp_path / "h2", "src")[0]


def test_novel_symbol_passes(tmp_path):
    tree(tmp_path / "base", "x = 1\n")
    tree(tmp_path / "head", "x = 1\n", "")
    assert novelty.check(prop("Fresh"), tmp_path / "base", tmp_path / "head", "src")[0]
