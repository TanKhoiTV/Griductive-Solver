# ruff: noqa: I001
"""Tests for the regional count-comparison extension (issue #40)."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import pytest

from griductive.core.contracts import CellInfo, Clue, EncodedKB, PublicState
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.comparison import encode_count_compare
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve as dpll_solve
from griductive.logic.evaluator import evaluate_clue
from griductive.logic.uniqueness import uniqueness_check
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


def test_count_compare_truth_table_matches_evaluator():
    cells = [cell.id for cell in _cells()]
    var_map = _var_map()
    clue = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "B1", "C1"),
        payload={
            "left": {"type": "cells", "cells": ["A1", "B1"]},
            "right": {"type": "cells", "cells": ["B1", "C1"]},
            "left_cells": ("A1", "B1"),
            "right_cells": ("B1", "C1"),
        },
    )

    for statuses in product(("criminal", "innocent"), repeat=len(cells)):
        assignment = dict(zip(cells, statuses))
        assignment_bools = {
            var_map.primary[cell_id]: status == "criminal"
            for cell_id, status in assignment.items()
        }
        clauses = encode_count_compare(clue, var_map)
        assert evaluate_clue(clue, assignment) == _satisfies(clauses, assignment_bools), (
            clue, assignment
        )


def test_count_compare_cancels_overlapping_region():
    var_map = _var_map()
    overlapping = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "B1", "C1"),
        payload={
            "left_cells": ("A1", "B1"),
            "right_cells": ("B1", "C1"),
        },
    )
    disjoint = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "C1"),
        payload={
            "left_cells": ("A1",),
            "right_cells": ("C1",),
        },
    )

    overlapping_clauses = {
        tuple(sorted(clause)) for clause in encode_count_compare(overlapping, var_map)
    }
    disjoint_clauses = {
        tuple(sorted(clause)) for clause in encode_count_compare(disjoint, var_map)
    }
    assert overlapping_clauses == disjoint_clauses


def test_count_compare_disjoint_regions_of_different_sizes():
    clue = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "B1", "C1", "D1"),
        payload={
            "left_cells": ("A1", "B1"),
            "right_cells": ("C1", "D1", "A1"),
        },
    )
    assert clue.payload["left_cells"] == ("A1", "B1")
    assert clue.payload["right_cells"] == ("C1", "D1", "A1")


def test_count_compare_identical_regions_is_tautology():
    var_map = _var_map()
    clue = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "B1"),
        payload={
            "left_cells": ("A1", "B1"),
            "right_cells": ("A1", "B1"),
        },
    )
    assert encode_count_compare(clue, var_map) == []


def test_count_compare_rejects_missing_resolved_cells():
    var_map = _var_map()
    clue = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1",),
        payload={
            "left": {"type": "cells", "cells": ["A1"]},
            "right": {"type": "cells", "cells": ["A1"]},
        },
    )
    with pytest.raises(ValueError):
        encode_count_compare(clue, var_map)


def test_witness_puzzle_loads_and_is_unique():
    def encode(state):
        var_map = build_var_map(state.cells)
        clauses = []
        for card in state.revealed:
            clue = card.clue
            if clue.kind in ("fact", "same", "different"):
                raw = encode_binary_clue(clue, var_map)
            elif clue.kind == "count_compare":
                raw = encode_count_compare(clue, var_map)
            else:
                raw = encode_counting_clue(clue, var_map)
            clauses.extend(tuple(c) for c in raw)
        for cell, status in state.proved:
            var = var_map.primary[cell]
            clauses.append((var,) if status == "criminal" else (-var,))
        return EncodedKB(
            var_map=var_map,
            clauses=tuple(clauses),
            primary_vars=len(var_map.primary),
            aux_vars=var_map.total_vars - len(var_map.primary),
            clause_count=len(clauses),
        )

    def solve_sat(clauses, n_vars, assumptions=None):
        return dpll_solve(clauses, n_vars, assumptions=assumptions or ())

    def solve_for_uniqueness(clauses, n_vars):
        return dpll_solve(clauses, n_vars)

    path = Path(__file__).resolve().parent / "fixtures" / "witness_count_compare.json"
    puzzle = load_puzzle(path)
    assert puzzle.id == "witness_count_compare"

    class Oracle:
        def entails(self, state, cell, status):
            kb = encode(state)
            var = kb.var_map.primary[cell]
            assumption = (-var,) if status == "criminal" else (var,)
            result = dpll_solve(kb.clauses, kb.var_map.total_vars, assumptions=assumption)
            return result.status == "UNSAT"

    engine = GameEngine(puzzle, Oracle())
    agent = LogicAgent(encode, solve_sat)
    assert agent.solve(engine) == "solved"

    full_state = engine.public_state()
    face_up_set = set(puzzle.face_up)
    full_kb = encode(
        PublicState(
            n=full_state.n,
            cells=full_state.cells,
            revealed=full_state.revealed,
            proved=tuple(
                (card.cell, card.status)
                for card in full_state.revealed
                if card.cell in face_up_set
            ),
            unsolved=(),
        )
    )
    assert uniqueness_check(full_kb, solve=solve_for_uniqueness) == "UNIQUE"