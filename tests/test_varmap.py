"""Tests for the deterministic variable map and region resolution (issue #37)."""

from griductive.core.contracts import CellInfo, row_major_order
from griductive.logic.varmap import (
    build_var_map,
    neighbors,
    resolve_region,
    validate_k,
)


def _cells():
    return [
        CellInfo(id="B2", name="Gwen", profession="x"),
        CellInfo(id="C2", name="Hugo", profession="y"),
        CellInfo(id="A1", name="Sam", profession="z"),
    ]


def test_primary_order_is_alphabetical_by_display_name():
    var_map = build_var_map(_cells())
    assert list(var_map.primary.keys()) == ["B2", "C2", "A1"]
    assert list(var_map.primary.values()) == [1, 2, 3]


def test_var_map_separates_auxiliary_variables():
    var_map = build_var_map(_cells(), aux_count=4)
    assert var_map.aux_start == 4
    assert var_map.total_vars == 7


def test_var_map_is_deterministic():
    first = build_var_map(_cells())
    second = build_var_map(list(reversed(_cells())))
    assert first == second


def test_validate_k_accepts_valid_values():
    validate_k(0, 3)
    validate_k(3, 3)
    validate_k(1, 3)


def test_validate_k_rejects_invalid_values():
    import pytest

    with pytest.raises(ValueError):
        validate_k(-1, 3)
    with pytest.raises(ValueError):
        validate_k(4, 3)
    with pytest.raises(ValueError):
        validate_k(True, 3)


def test_neighbors_excludes_self_and_sorts_row_major():
    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    result = neighbors("B2", n)
    assert "B2" not in result
    assert result == ("A1", "B1", "C1", "A2", "C2", "A3", "B3", "C3")
    assert list(result) == sorted(result, key=position.__getitem__)


def test_corner_neighbors_count():
    assert len(neighbors("A1", 3)) == 3


def test_resolve_region_row():
    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    region = {"type": "row", "index": 2}
    assert resolve_region(region, n=n, position=position) == ("A2", "B2", "C2")


def test_resolve_region_column():
    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    region = {"type": "column", "letter": "B"}
    assert resolve_region(region, n=n, position=position) == ("B1", "B2", "B3")


def test_resolve_region_neighbors():
    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    region = {"type": "neighbors", "cell": "B2"}
    result = resolve_region(region, n=n, position=position)
    assert "B2" not in result
    assert len(result) == 8


def test_resolve_region_cells_distinct_and_sorted():
    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    region = {"type": "cells", "cells": ["C1", "A1", "B2"]}
    assert resolve_region(region, n=n, position=position) == ("A1", "C1", "B2")


def test_resolve_region_cells_duplicate_rejected():
    import pytest

    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    region = {"type": "cells", "cells": ["A1", "A1"]}
    with pytest.raises(ValueError):
        resolve_region(region, n=n, position=position)


def test_resolve_region_invalid_type_rejected():
    import pytest

    n = 3
    position = {cell: i for i, cell in enumerate(row_major_order(n))}
    with pytest.raises(ValueError):
        resolve_region({"type": "diagonal"}, n=n, position=position)


