"""Tests for the counting clue templates (issue #39, ADR-005)."""

from griductive.core.contracts import CellInfo, Clue
from griductive.logic.counting import (
    encode_at_least,
    encode_at_most,
    encode_counting_clue,
    encode_exactly,
)
from griductive.logic.varmap import build_var_map


def test_at_most_zero_forbids_any_true():
    assert encode_at_most(0, [1, 2]) == [[-1], [-2]]


def test_at_most_edge_k_equals_size():
    assert encode_at_most(2, [1, 2]) == []


def test_at_least_size_requires_all_true():
    assert encode_at_least(2, [1, 2]) == [[1], [2]]


def test_at_least_one_on_two_vars():
    assert encode_at_least(1, [1, 2]) == [[1, 2]]


def test_at_least_zero_is_empty():
    assert encode_at_least(0, [1, 2]) == []


def test_exactly_one_on_two_vars():
    assert encode_exactly(1, [1, 2]) == [[1, 2], [-1, -2]]


def test_exactly_zero_on_two_vars():
    assert encode_exactly(0, [1, 2]) == [[-1], [-2]]


def test_exactly_size_on_two_vars():
    assert encode_exactly(2, [1, 2]) == [[1], [2]]


def test_counting_clue_at_least():
    cells = [
        CellInfo(id="A1", name="A", profession="x"),
        CellInfo(id="B1", name="B", profession="y")
    ]
    var_map = build_var_map(cells)
    clue = Clue(id="A1", kind="at_least", region_cells=("A1", "B1"), k=1)
    assert encode_counting_clue(clue, var_map) == [[1, 2]]


def test_counting_clue_exactly():
    cells = [
        CellInfo(id="A1", name="A", profession="x"),
        CellInfo(id="B1", name="B", profession="y")
    ]
    var_map = build_var_map(cells)
    clue = Clue(id="A1", kind="exactly", region_cells=("A1", "B1"), k=1)
    assert encode_counting_clue(clue, var_map) == [[1, 2], [-1, -2]]


def test_counting_clue_at_most():
    cells = [
        CellInfo(id="A1", name="A", profession="x"),
        CellInfo(id="B1", name="B", profession="y")
    ]
    var_map = build_var_map(cells)
    clue = Clue(id="A1", kind="at_most", region_cells=("A1", "B1"), k=0)
    assert encode_counting_clue(clue, var_map) == [[-1], [-2]]


def test_counting_clue_rejects_invalid_k():
    import pytest

    cells = [CellInfo(id="A1", name="A", profession="x")]
    var_map = build_var_map(cells)
    clue = Clue(id="A1", kind="exactly", region_cells=("A1",), k=2)
    with pytest.raises(ValueError):
        encode_counting_clue(clue, var_map)
