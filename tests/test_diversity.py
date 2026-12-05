from evergreen import diversity
from evergreen.models import Proposal


def P(slug, cat, files, text):
    return Proposal(slug=slug, title=text, category=cat, summary=text, target_files=files)


def test_cosine_identical_and_disjoint():
    a, b, c = diversity.tfidf([["x", "y"], ["x", "y"], ["p", "q"]])
    assert diversity.cosine(a, b) > 0.99
    assert diversity.cosine(a, c) == 0


def test_same_category_same_file_is_rejected():
    ps = [P("one", "parameter-type", ["a.py"], "alpha beta gamma"),
          P("two", "parameter-type", ["a.py"], "delta epsilon zeta"),
          P("three", "help-rendering", ["b.py"], "eta theta iota")]
    chosen = diversity.select(ps, 3, 0.45)
    assert [p.slug for p in chosen] == ["one", "three"]
    assert ps[1].status == "rejected" and "substantively" in ps[1].reasons[0]


def test_budget_caps_selection():
    ps = [P(f"p{i}", c, [f"{i}.py"], f"unique{i} words{i}") for i, c in enumerate(["parameter-type", "help-rendering", "command-dispatch"])]
    assert len(diversity.select(ps, 2, 0.45)) == 2
    assert ps[2].status == "rejected"


def test_patch_distinctness_diagonal_is_one():
    m = diversity.patch_distinctness({"a": "+++ b/x.py\n+def alpha_one(): pass", "b": "+++ b/y.py\n+def beta_two(): pass"})
    assert m["a"]["a"] == 1.0 and m["a"]["b"] < 0.3
