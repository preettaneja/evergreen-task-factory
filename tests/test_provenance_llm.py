import json

import pytest

from evergreen import llm, provenance
from evergreen.config import Config


def test_merkle_root_is_order_independent_and_sensitive():
    a = provenance.root_of({"x": "1", "y": "2"})
    assert a == provenance.root_of({"y": "2", "x": "1"})
    assert a != provenance.root_of({"x": "1", "y": "3"})


def make_cfg(tmp_path):
    cfg = Config(root=tmp_path)
    t = cfg.tasks_dir / "demo"
    t.mkdir(parents=True)
    (t / "task.toml").write_text("x=1\n")
    (t / "instruction.md").write_text("hello\n")
    cfg.cassette_dir.mkdir()
    return cfg


def test_manifest_detects_tampering(tmp_path):
    cfg = make_cfg(tmp_path)
    provenance.write(cfg)
    assert provenance.verify(cfg) == []
    (cfg.tasks_dir / "demo" / "instruction.md").write_text("tampered\n")
    problems = provenance.verify(cfg)
    assert problems and any("demo" in p for p in problems)


def test_budget_blocks_live_calls_but_not_replays():
    b = llm.Budget(max_calls=1)
    live = llm.LLMResponse("x", "m", "anthropic", 10, 10)
    b.charge(live, "a")
    with pytest.raises(llm.BudgetExceeded):
        b.charge(live, "b")
    r = llm.Budget(max_calls=0)
    r.charge(llm.LLMResponse("x", "m", "replay", replayed=True), "a")


def test_replay_provider_reads_cassette_and_errors_clearly(tmp_path):
    (tmp_path / "k.txt").write_text("#! model: demo-model\nbody\n")
    p = llm.ReplayProvider(tmp_path)
    resp = p.complete(llm.LLMRequest(key="k", system="", user=""))
    assert resp.replayed and resp.model == "demo-model"
    with pytest.raises(llm.LLMError, match="no cassette"):
        p.complete(llm.LLMRequest(key="missing", system="", user=""))
