"""Tests for direct semantic evaluators and their cross-check with encoders (issue #17)."""

from __future__ import annotations

from itertools import product

import pytest

from griductive.core.contracts import Cell, CellInfo, Clue, Status
from griductive.logic.binary import encode_binary_clue
from griductive.logic.counting import encode_counting_clue
from griductive.logic.evaluator import EVALUATORS, evaluate_clue
from griductive.logic.varmap import build_var_map

STATUSES: tuple[Status, Status] = ("criminal", "innocent")


def _cells():
    return [
        CellInfo(id="A1", name="Alice", profession="x"),
        CellInfo(id="B1", name="Bob", profession="y"),
        CellInfo(id="C1", name="Carol", profession="z"),
        CellInfo(id="D1", name="Dave", profession="w"),
    ]


def _var_map():
    return build_var_map(_cells())


def test_fact_true_for_matching_status():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="fact", region_cells=("A1",), status="criminal")
    assert evaluate_clue(clue, assignment) is True


def test_fact_false_for_mismatched_status():
    assignment: dict[Cell, Status] = {"A1": "innocent"}
    clue = Clue(id="A1", kind="fact", region_cells=("A1",), status="criminal")
    assert evaluate_clue(clue, assignment) is False


def test_same_true_when_statuses_match():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "criminal"}
    clue = Clue(id="A1", kind="same", region_cells=("A1", "B1"))
    assert evaluate_clue(clue, assignment) is True


def test_same_false_when_statuses_differ():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "innocent"}
    clue = Clue(id="A1", kind="same", region_cells=("A1", "B1"))
    assert evaluate_clue(clue, assignment) is False


def test_different_true_when_statuses_differ():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "innocent"}
    clue = Clue(id="A1", kind="different", region_cells=("A1", "B1"))
    assert evaluate_clue(clue, assignment) is True


def test_different_false_when_statuses_match():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "criminal"}
    clue = Clue(id="A1", kind="different", region_cells=("A1", "B1"))
    assert evaluate_clue(clue, assignment) is False


def test_exactly_counts_criminal_status():
    assignment: dict[Cell, Status] = {
        "A1": "criminal", "B1": "innocent",
        "C1": "criminal", "D1": "innocent"
    }
    clue = Clue(id="A1", kind="exactly", region_cells=("A1", "B1", "C1", "D1"), k=2)
    assert evaluate_clue(clue, assignment) is True


def test_at_least_counts_criminal_status():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "innocent"}
    clue = Clue(id="A1", kind="at_least", region_cells=("A1", "B1"), k=1)
    assert evaluate_clue(clue, assignment) is True


def test_at_most_counts_criminal_status():
    assignment: dict[Cell, Status] = {"A1": "innocent", "B1": "innocent"}
    clue = Clue(id="A1", kind="at_most", region_cells=("A1", "B1"), k=0)
    assert evaluate_clue(clue, assignment) is True


def test_evaluate_clue_rejects_unknown_kind():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="mystery", region_cells=("A1",))
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_fact_requires_one_region_cell():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="fact", region_cells=("A1", "B1"), status="criminal")
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_same_requires_two_region_cells():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="same", region_cells=("A1",))
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_counting_requires_k():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="exactly", region_cells=("A1",))
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_counting_rejects_invalid_k():
    assignment: dict[Cell, Status] = {"A1": "criminal"}
    clue = Clue(id="A1", kind="exactly", region_cells=("A1",), k=2)
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_count_compare_counts_criminal_status():
    assignment: dict[Cell, Status] = {
        "A1": "criminal", "B1": "innocent", "C1": "criminal"
    }
    clue = Clue(
        id="A1",
        kind="count_compare",
        region_cells=("A1", "B1", "C1"),
        payload={"left_cells": ("A1", "B1"), "right_cells": ("B1", "C1")},
    )
    assert evaluate_clue(clue, assignment) is True


def test_compound_selects_the_criminal_branch():
    assignment: dict[Cell, Status] = {
        "A1": "criminal", "B1": "criminal", "C1": "innocent"
    }
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1", "C1"),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1", "B1", "C1"),
            "if_criminal": {"type": "at_least", "k": 2},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    assert evaluate_clue(clue, assignment) is True


def test_compound_selects_the_innocent_branch():
    assignment: dict[Cell, Status] = {
        "A1": "innocent", "B1": "criminal", "C1": "innocent"
    }
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1", "C1"),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1", "B1", "C1"),
            "if_criminal": {"type": "at_least", "k": 2},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    assert evaluate_clue(clue, assignment) is False


def test_compound_innocent_branch_can_be_satisfied():
    assignment: dict[Cell, Status] = {
        "A1": "innocent", "B1": "innocent", "C1": "innocent"
    }
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1", "C1"),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1", "B1", "C1"),
            "if_criminal": {"type": "at_least", "k": 2},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    assert evaluate_clue(clue, assignment) is True


def test_compound_supports_at_most_branch():
    assignment: dict[Cell, Status] = {
        "A1": "criminal", "B1": "criminal", "C1": "innocent"
    }
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1", "C1"),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1", "B1", "C1"),
            "if_criminal": {"type": "at_most", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    assert evaluate_clue(clue, assignment) is False


def test_compound_requires_a_single_guard_cell():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "innocent"}
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1"),
        payload={
            "guard_cells": ("A1", "B1"),
            "body_cells": ("A1", "B1"),
            "if_criminal": {"type": "at_least", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_compound_rejects_a_non_counting_branch():
    assignment: dict[Cell, Status] = {"A1": "criminal", "B1": "innocent"}
    clue = Clue(
        id="A1",
        kind="compound",
        region_cells=("A1", "B1"),
        payload={
            "guard_cells": ("A1",),
            "body_cells": ("A1", "B1"),
            "if_criminal": {"type": "same", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        },
    )
    with pytest.raises(ValueError):
        evaluate_clue(clue, assignment)


def test_evaluator_is_table_driven():
    assert set(EVALUATORS) == {
        "fact", "same", "different", "exactly", "at_least", "at_most",
        "count_compare", "compound",
    }


def _satisfies(clauses, assignment_bools):
    return all(
        any(
            (literal > 0 and assignment_bools[abs(literal)])
            or (literal < 0 and not assignment_bools[abs(literal)])
            for literal in clause
        )
        for clause in clauses
    )


def test_evaluator_agrees_with_encodings_on_small_board():
    cells = _cells()
    var_map = _var_map()
    cell_ids = [cell.id for cell in cells]

    clues = [
        Clue(id="A1", kind="fact", region_cells=("A1",), status="criminal"),
        Clue(id="B1", kind="same", region_cells=("B1", "C1")),
        Clue(id="C1", kind="different", region_cells=("C1", "D1")),
        Clue(id="D1", kind="exactly", region_cells=("A1", "B1", "C1", "D1"), k=2),
        Clue(id="A1", kind="at_least", region_cells=("A1", "B1"), k=1),
        Clue(id="B1", kind="at_most", region_cells=("C1", "D1"), k=0),
    ]

    for statuses in product(("criminal", "innocent"), repeat=len(cell_ids)):
        assignment = dict(zip(cell_ids, statuses))
        assignment_bools = {
            var_map.primary[cell_id]: status == "criminal"
            for cell_id, status in assignment.items()
        }

        for clue in clues:
            if clue.kind in ("fact", "same", "different"):
                clauses = encode_binary_clue(clue, var_map)
            else:
                clauses = encode_counting_clue(clue, var_map)

            expected = _satisfies(clauses, assignment_bools)
            actual = evaluate_clue(clue, assignment)
            assert actual == expected, (clue, assignment)
