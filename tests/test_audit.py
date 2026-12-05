from evergreen import audit

INSTR = "Add `exclusive_with`. When both are given, fail with `cannot be used together`."
TEST_OK = "def test_a(runner):\n    assert 'cannot be used together' in 'cannot be used together'\n"


def test_leakage_flags_copied_code_lines():
    patch = "+++ b/x.py\n+    return self.convert(value, param, ctx).total_seconds()\n"
    assert audit.leakage("Use `return self.convert(value, param, ctx).total_seconds()` here", patch)
    assert not audit.leakage("Describe behaviour only", patch)


def test_leakage_ignores_short_and_comment_lines():
    assert not audit.leakage("x = 1 # and so on", "+++ b/a\n+x = 1\n+# a long explanatory comment about the thing")


def test_hermeticity_flags_network_and_sleep():
    bad = {"t.py": "import time\ndef test_a():\n    time.sleep(1)\n    import requests\n"}
    assert audit.hermeticity(bad)
    assert not audit.hermeticity({"t.py": "def test_a():\n    assert 1\n"})


def test_alignment_detects_unspecified_behaviour():
    tests = {"t.py": "def test_a():\n    assert 'secret undocumented message' == 'x'\n"}
    res = audit.alignment(INSTR, tests, set(), set())
    assert res["score"] < 1.0 and res["uncovered"]
