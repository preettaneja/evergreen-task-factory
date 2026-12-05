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
