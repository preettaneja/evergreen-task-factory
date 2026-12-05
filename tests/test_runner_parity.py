"""Container-parity round: tests that need host tooling must not enter the regression set."""
import sys

from evergreen import runner


def test_bare_path_round_flags_host_dependent_tests(tmp_path):
    (tmp_path / "test_env.py").write_text(
        "import shutil\n"
        "def test_ok():\n    assert True\n"
        "def test_needs_ls():\n    assert shutil.which('ls') is not None\n")
    scan = runner.scan_baseline(tmp_path, sys.executable, rounds=1)
    assert "test_env.py::test_ok" in scan["passed"]
    assert scan["env_sensitive"] == ["test_env.py::test_needs_ls"]
    assert "test_env.py::test_needs_ls" not in scan["passed"]


def test_harbor_merge_ignores_meta_file(tmp_path):
    import json
    from types import SimpleNamespace

    from evergreen import report

    (tmp_path / "harbor-t.json").write_text(json.dumps([
        {"task": "t", "kind": "nop", "rewards": [0.0]}, {"task": "t", "kind": "oracle", "rewards": [1.0]}]))
    (tmp_path / "harbor-meta.json").write_text(json.dumps({"version": "0.25.x", "run_url": "u"}))
    out = report._harbor(SimpleNamespace(reports_dir=tmp_path))
    assert out["tasks"]["t"] == {"nop": 0.0, "oracle": 1.0}
    assert out["run_url"] == "u"
