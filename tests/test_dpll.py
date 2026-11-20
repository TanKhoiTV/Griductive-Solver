"""Unit tests for DPLL SAT Solver.

Covers:
- Basic SAT / UNSAT resolution
- Example from Project 2 PDF §3.4
- Complete assignment validation (tuple[bool, ...] addressed as assignment[i - 1])
- Statistics tracking (decisions, propagations, backtracks, runtime_s)
- Deterministic reproducibility per ADR-006
- Assumptions contract and independence between consecutive calls (Issue #43, Boundary B2)
- Module-level solve() functional interface from Boundary 2.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from griductive.core.contracts import SATResult, SatStats
from griductive.logic.dpll import DPLLSolver, solve


def test_empty_clauses() -> None:
    solver = DPLLSolver()
    result = solver.solve([], num_vars=3)
    assert isinstance(result, SATResult)
    assert isinstance(result.stats, SatStats)
    assert result.status == "SAT"
    assert isinstance(result.assignment, tuple)
    assert len(result.assignment) == 3


def test_explicit_empty_clause_is_unsat() -> None:
    solver = DPLLSolver()
    result = solver.solve([[]], num_vars=2)
    assert result.status == "UNSAT"
    assert result.assignment is None


def test_simple_sat() -> None:
    solver = DPLLSolver()
    # (x1 or x2) and (-x1 or x2) => x2 must be True
    clauses = [[1, 2], [-1, 2]]
    result = solver.solve(clauses, num_vars=2)
    assert result.status == "SAT"
    assert result.assignment is not None
    assert result.assignment[2 - 1] is True


def test_simple_unsat() -> None:
    solver = DPLLSolver()
    # x1 and -x1
    clauses = [[1], [-1]]
    result = solver.solve(clauses, num_vars=1)
    assert result.status == "UNSAT"
    assert result.assignment is None
    assert result.stats.backtracks >= 0
    assert result.stats.runtime_s >= 0.0


def test_example_from_pdf_section_3_4() -> None:
    """Verifies the exact example from §3.4 of the project specification.

    Characters A and B:
    KB = (C_A or C_B) and (not C_A or C_B)
    Variables: C_A = 1, C_B = 2.
    - KB is SAT.
    - KB and not C_B is UNSAT  => KB |= C_B (B is Criminal).
    - KB and C_A is SAT, and KB and not C_A is SAT => A is UNKNOWN.
    """
    kb = [[1, 2], [-1, 2]]

    # 1. Base KB is SAT
    res_base = solve(kb, n_vars=2)
    assert res_base.status == "SAT"

    # 2. Entailment check for B: assume not C_B (-2)
    res_not_b = solve(kb, n_vars=2, assumptions=[-2])
    assert res_not_b.status == "UNSAT", "KB and -C_B must be UNSAT, proving B is Criminal"

    # 3. Entailment check for A:
    # Test KB and not C_A (-1)
    res_not_a = solve(kb, n_vars=2, assumptions=[-1])
    assert res_not_a.status == "SAT", "KB and -C_A is SAT"

    # Test KB and C_A (+1)
    res_pos_a = solve(kb, n_vars=2, assumptions=[1])
    assert res_pos_a.status == "SAT", "KB and +C_A is SAT"
    # Since both are SAT, A is UNKNOWN


def test_assumptions_contract_independence() -> None:
    """Verifies Issue #43 and Boundary B2:

    Consecutive calls with different assumptions give independent answers
    and temporary assumptions never leak or inflate clauses.
    """
    kb = [[1, 2], [-1, 2]]

    # Call 1 with assumption -2 => UNSAT
    res1 = solve(kb, n_vars=2, assumptions=[-2])
    assert res1.status == "UNSAT"

    # Call 2 with assumption +2 => SAT (proves -2 was not retained)
    res2 = solve(kb, n_vars=2, assumptions=[2])
    assert res2.status == "SAT"
    assert res2.assignment is not None
    assert res2.assignment[2 - 1] is True

    # Call 3 with assumption -1 => SAT
    res3 = solve(kb, n_vars=2, assumptions=[-1])
    assert res3.status == "SAT"
    assert res3.assignment is not None
    assert res3.assignment[1 - 1] is False
    assert res3.assignment[2 - 1] is True

    # Call 4 with contradictory assumptions [1, -1] => immediate UNSAT
    res4 = solve(kb, n_vars=2, assumptions=[1, -1])
    assert res4.status == "UNSAT"

    # Call 5 with no assumptions => still SAT
    res5 = solve(kb, n_vars=2)
    assert res5.status == "SAT"


def test_complete_assignment_validates_all_clauses() -> None:
    """Every clause must be satisfied by the returned complete assignment."""
    clauses = [
        [1, 2, 3],
        [-1, -2],
        [-2, -3],
        [1, -3],
    ]
    result = solve(clauses, n_vars=3)
    assert result.status == "SAT"
    assert result.assignment is not None
    assert isinstance(result.assignment, tuple)
    assert len(result.assignment) == 3

    for clause in clauses:
        assert any(
            (lit > 0 and result.assignment[abs(lit) - 1])
            or (lit < 0 and not result.assignment[abs(lit) - 1])
            for lit in clause
        )


def test_deterministic_reproducibility() -> None:
    """Per ADR-006, multiple runs on the exact same CNF yield identical metrics."""
    clauses = [
        [1, 2, 3],
        [-1, 2],
        [-2, 3],
        [-3, 1],
        [-1, -2, -3],
    ]

    first_run = solve(clauses, n_vars=3)
    for _ in range(5):
        run = solve(clauses, n_vars=3)
        assert run.status == first_run.status
        assert run.assignment == first_run.assignment
        assert run.stats.decisions == first_run.stats.decisions
        assert run.stats.propagations == first_run.stats.propagations
        assert run.stats.backtracks == first_run.stats.backtracks


def test_pigeonhole_unsat() -> None:
    """Classic Pigeonhole Principle (3 pigeons into 2 holes) must be UNSAT.

    Variables: p_ij (pigeon i in hole j), i in {1,2,3}, j in {1,2}
    p_11=1, p_12=2, p_21=3, p_22=4, p_31=5, p_32=6
    """
    clauses = [
        # Each pigeon in at least one hole:
        [1, 2],
        [3, 4],
        [5, 6],
        # No two pigeons in hole 1:
        [-1, -3],
        [-1, -5],
        [-3, -5],
        # No two pigeons in hole 2:
        [-2, -4],
        [-2, -6],
        [-4, -6],
    ]
    res = solve(clauses, n_vars=6)
    assert res.status == "UNSAT"
    assert res.stats.backtracks > 0
    assert res.stats.decisions > 0


def test_cross_process_determinism() -> None:
    """Per ADR-006, identical CNFs yield identical counts across PYTHONHASHSEED values."""
    source_root = str(Path(__file__).resolve().parent.parent / "Source")
    script = (
        "import json; "
        "from griductive.logic.dpll import solve; "
        "r = solve([[1, 2, 3], [-1, 2], [-2, 3], [-3, 1], [-1, -2, -3]], n_vars=3); "
        "print(json.dumps([r.status, r.assignment, "
        "r.stats.decisions, r.stats.propagations, r.stats.backtracks]))"
    )

    outputs: list[str] = []
    for seed in ("0", "1", "12345", "99999"):
        env = os.environ.copy()
        env["PYTHONHASHSEED"] = seed
        env["PYTHONPATH"] = source_root
        proc = subprocess.run(
            [sys.executable, "-c", script],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        outputs.append(json.loads(proc.stdout.strip()))

    assert all(out == outputs[0] for out in outputs[1:])
