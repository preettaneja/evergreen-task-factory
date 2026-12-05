from evergreen import mutate

SRC = "def f(a, b):\n    if a > b:\n        return a + b\n    return a - b\n"


def test_sites_only_on_requested_lines():
    all_sites = mutate.enumerate_sites(SRC, {2, 3, 4})
    only_line3 = mutate.enumerate_sites(SRC, {3})
    assert len(all_sites) > len(only_line3) > 0
    assert all(line == 3 for _, line, _ in only_line3)


def test_mutation_changes_behaviour_and_is_deterministic():
    k = mutate.enumerate_sites(SRC, {3})[0][0]
    out1, applied = mutate.mutate_source(SRC, {3}, k)
    out2, _ = mutate.mutate_source(SRC, {3}, k)
    assert out1 == out2 and out1 != SRC and applied[0] == 3
    ns = {}
    exec(out1, ns)
    assert ns["f"](3, 1) != 4


def test_no_site_returns_none():
    assert mutate.mutate_source("x = 1\n", {1}, 99) is None
