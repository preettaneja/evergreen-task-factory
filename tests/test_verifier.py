"""End-to-end test of the shipped verifier against a miniature repository."""
import json
import subprocess
import sys
from pathlib import Path

VERIFY = Path(__file__).resolve().parents[1] / "src" / "evergreen" / "assets" / "verify.py"


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def setup(tmp_path, feature_present):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "lib.py").write_text("def old(): return 1\n" + ("def new(): return 2\n" if feature_present else ""))
    (repo / "tests" / "test_old.py").write_text("import lib\ndef test_old():\n    assert lib.old() == 1\n")
    sh(repo, "git", "init", "-q")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    tdir = tmp_path / "tests_dir"
    (tdir / "overlay" / "tests").mkdir(parents=True)
    (tdir / "overlay" / "tests" / "test_new.py").write_text("import lib\ndef test_new():\n    assert lib.new() == 2\n")
    (tdir / "fail_to_pass.json").write_text(json.dumps(["tests/test_new.py::test_new"]))
    (tdir / "pass_to_pass.json").write_text(json.dumps(["tests/test_old.py::test_old"]))
    return repo, tdir


def run(tmp_path, repo, tdir):
    reward = tmp_path / "out" / "reward.txt"
    subprocess.run([sys.executable, str(VERIFY), "--repo", str(repo), "--tests-dir", str(tdir),
                    "--reward", str(reward), "--report", str(tmp_path / "out" / "r.json")],
                   capture_output=True, text=True)
    return reward.read_text().strip()


def test_nop_scores_zero(tmp_path):
    repo, tdir = setup(tmp_path, feature_present=False)
    assert run(tmp_path, repo, tdir) == "0.0"


def test_oracle_scores_one(tmp_path):
    repo, tdir = setup(tmp_path, feature_present=True)
    assert run(tmp_path, repo, tdir) == "1.0"


def test_regression_forces_zero_even_when_feature_passes(tmp_path):
    repo, tdir = setup(tmp_path, feature_present=True)
    (repo / "lib.py").write_text("def old(): return 99\ndef new(): return 2\n")
    assert run(tmp_path, repo, tdir) == "0.0"


def test_stale_reward_is_deleted_and_tests_are_restored(tmp_path):
    repo, tdir = setup(tmp_path, feature_present=False)
    reward = tmp_path / "out" / "reward.txt"
    reward.parent.mkdir()
    reward.write_text("1.0\n")
    (repo / "tests" / "test_old.py").write_text("def test_old():\n    assert True\n")  # agent weakens a test
    (repo / "lib.py").write_text("def old(): return 99\n")
    assert run(tmp_path, repo, tdir) == "0.0"
