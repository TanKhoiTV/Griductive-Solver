"""Tests for the binary clue templates (issue #38)."""

from griductive.core.contracts import CellInfo, Clue
from griductive.logic.binary import (
    encode_binary_clue,
    encode_different,
    encode_fact,
    encode_same,
)
from griductive.logic.varmap import build_var_map


def _var_map():
    cells = [
        CellInfo(id="A1", name="Alice", profession="x"),
        CellInfo(id="B1", name="Bob", profession="y"),
    ]
    return build_var_map(cells)


def test_fact_criminal_is_unit_positive():
    assert encode_fact(1, "criminal") == [[1]]


def test_fact_innocent_is_unit_negative():
    assert encode_fact(1, "innocent") == [[-1]]


def test_same_is_bidirectional_implication():
    assert encode_same(1, 2) == [[-1, 2], [-2, 1]]


def test_different_is_xor():
    assert encode_different(1, 2) == [[1, 2], [-1, -2]]


def test_encode_binary_clue_fact():
    var_map = _var_map()
    clue = Clue(id="A1", kind="fact", region_cells=("A1",), status="criminal")
    assert encode_binary_clue(clue, var_map) == [[1]]


def test_encode_binary_clue_same():
    var_map = _var_map()
    clue = Clue(id="A1", kind="same", region_cells=("A1", "B1"))
    assert encode_binary_clue(clue, var_map) == [[-1, 2], [-2, 1]]


def test_encode_binary_clue_different():
    var_map = _var_map()
    clue = Clue(id="A1", kind="different", region_cells=("A1", "B1"))
    assert encode_binary_clue(clue, var_map) == [[1, 2], [-1, -2]]
