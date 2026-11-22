"""Tests for the compound-clue extension encoder (issue #41)."""

from __future__ import annotations

from itertools import product

import pytest

from griductive.core.contracts import CellInfo, Clue
from griductive.logic.compound import encode_compound
from griductive.logic.evaluator import evaluate_clue
from griductive.logic.varmap import build_var_map


def _cells() -> list[CellInfo]:
    return [
        CellInfo(id="A1", name="Alice", profession="x"),
        CellInfo(id="B1", name="Bob", profession="y"),
        CellInfo(id="C1", name="Carol", profession="z"),
        CellInfo(id="D1", name="Dave", profession="w"),
    ]


def _var_map():
    return build_var_map(_cells())


def _satisfies(clauses, assignment_bools):
    return all(
        any(
            (literal > 0 and assignment_bools[abs(literal)])
            or (literal < 0 and not assignment_bools[abs(literal)])
            for literal in clause
        )
        for clause in clauses
    )


def _compound_clue(*, guard: str = "A1", body=("A1", "B1", "C1")) -> Clue:
    return Clue(
        id="A1",
        kind="compound",
        region_cells=tuple(dict.fromkeys((guard, *body))),
        payload={
            "guard_cells": (guard,),
            "body_cells": tuple(body),
            "if_criminal": {"type": "at_least", "k": 2},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )


def test_compound_truth_table_matches_evaluator():
    cells = [cell.id for cell in _cells()]
    var_map = _var_map()

    for clue in (_compound_clue(), _compound_clue(guard="D1")):
        for statuses in product(("criminal", "innocent"), repeat=len(cells)):
            assignment = dict(zip(cells, statuses))
            assignment_bools = {
                var_map.primary[cell_id]: status == "criminal"
                for cell_id, status in assignment.items()
            }
            clauses = encode_compound(clue, var_map)
            assert evaluate_clue(clue, assignment) == _satisfies(
                clauses, assignment_bools
            ), (clue, assignment)


def test_compound_widens_and_drops_tautologies_for_the_adr_example():
    var_map = _var_map()
    clue = _compound_clue()

    clauses = {tuple(sorted(clause)) for clause in encode_compound(clue, var_map)}

    # Variables are A1=1, B1=2, C1=3, D1=4.
    assert clauses == {(-1, 2, 3), (-2, 1), (-3, 1)}


def test_compound_guard_outside_the_body_is_added_to_every_clause():
    var_map = _var_map()
    clue = _compound_clue(guard="D1")

    clauses = encode_compound(clue, var_map)

    assert clauses
    assert all(4 in clause or -4 in clause for clause in clauses)


def test_compound_tautological_branches_produce_no_clauses():
    var_map = _var_map()
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1",),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1",),
            "if_criminal": {"type": "at_least", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )

    assert encode_compound(clue, var_map) == []


def test_compound_rejects_missing_resolved_cells():
    var_map = _var_map()
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1",),
        payload={
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "cells", "cells": ["A1"]},
            "if_criminal": {"type": "at_least", "k": 0},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )

    with pytest.raises(ValueError):
        encode_compound(clue, var_map)


def test_compound_rejects_a_multi_cell_guard():
    var_map = _var_map()
    clue = _compound_clue(guard="A1")
    clue = Clue(
        id=clue.id,
        kind=clue.kind,
        region_cells=clue.region_cells,
        payload={**clue.payload, "guard_cells": ("A1", "B1")},
    )

    with pytest.raises(ValueError):
        encode_compound(clue, var_map)


def test_compound_rejects_a_non_counting_branch():
    var_map = _var_map()
    clue = _compound_clue()
    clue = Clue(
        id=clue.id,
        kind=clue.kind,
        region_cells=clue.region_cells,
        payload={**clue.payload, "if_criminal": {"type": "same", "k": 1}},
    )

    with pytest.raises(ValueError):
        encode_compound(clue, var_map)


def test_compound_rejects_a_branch_k_outside_the_body():
    var_map = _var_map()
    clue = _compound_clue()
    clue = Clue(
        id=clue.id,
        kind=clue.kind,
        region_cells=clue.region_cells,
        payload={**clue.payload, "if_criminal": {"type": "at_least", "k": 4}},
    )

    with pytest.raises(ValueError):
        encode_compound(clue, var_map)
