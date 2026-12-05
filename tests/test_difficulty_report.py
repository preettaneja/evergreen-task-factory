import json

from evergreen import difficulty, report
from evergreen.config import Config


def test_difficulty_grows_with_size():
    small = difficulty.estimate("+++ b/a.py\n@@\n+x = 1\n", 2, "short")
    big_patch = "+++ b/a.py\n@@\n" + "".join(f"+if a{i}: return {i}\n" for i in range(80))
    big = difficulty.estimate(big_patch, 30, "long " * 200)
    assert small["difficulty"] == "easy" and big["difficulty_score"] > small["difficulty_score"]


def test_proposal_gate_classification():
    assert report._gate_of(["`x` already exists at the baseline commit"]) == "novelty"
    assert report._gate_of(["same category and 100% file overlap"]) == "diversity"


def test_site_payload_and_data_js_are_safe(tmp_path):
    cfg = Config(root=tmp_path)
    cfg.site.github = "me/repo"
    run = {"meta": {}, "proposals": [{"status": "rejected", "reasons": ["</script> already exists"]}], "tasks": []}
    payload = report.build_payload(cfg, run)
    assert payload["site"]["repo_url"] == "https://github.com/me/repo" and payload["harbor"] is None
    assert payload["proposals"][0]["gate"] == "novelty"
