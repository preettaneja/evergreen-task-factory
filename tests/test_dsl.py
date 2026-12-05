import pytest

from evergreen import dsl

PROPOSAL = """#! model: x
### PROPOSAL
slug: a-b
title: A thing
category: parameter-type
target_files: src/x.py, src/y.py
symbols: Foo, Bar
summary: does it
"""

SPEC = """### META
title: T
summary: S
### INSTRUCTION
# Do it
### EDIT src/x.py
<<<<<<< SEARCH
old = 1
=======
old = 2
>>>>>>> REPLACE
### TEST tests/test_x.py
def test_a():
    assert True
"""


def test_parse_proposals_fields():
    (p,) = dsl.parse_proposals(dsl.strip_cassette_header(PROPOSAL))
    assert p.slug == "a-b" and p.symbols == ["Foo", "Bar"] and p.target_files == ["src/x.py", "src/y.py"]


def test_unknown_category_is_rejected_with_actionable_message():
    with pytest.raises(dsl.SpecError, match="category"):
        dsl.parse_proposals(PROPOSAL.replace("parameter-type", "nonsense"))


def test_missing_fields_are_reported():
    with pytest.raises(dsl.SpecError, match="missing"):
        dsl.parse_proposals("### PROPOSAL\nslug: x\n")


def test_parse_spec_roundtrip():
    spec = dsl.parse_spec(SPEC, "slug")
    assert spec.edits[0].search == "old = 1" and spec.edits[0].replace == "old = 2"
    assert "tests/test_x.py" in spec.tests


def test_edit_without_block_fails():
    with pytest.raises(dsl.SpecError):
        dsl.parse_edit_blocks("a.py", "no blocks here")
