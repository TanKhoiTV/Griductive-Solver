"""Check the observable outcomes and SAT queries of ADR-008."""

from itertools import product
from types import SimpleNamespace

import pytest

from griductive.logic.uniqueness import uniqueness_check


@pytest.mark.parametrize(
    ("clauses", "expected", "blocking_clause"),
    [
        pytest.param(((1, 2),), "AMBIGUOUS", (1, -2), id="different-character-status"),
        pytest.param(((1,), (-2,)), "UNIQUE", (-1, 2), id="free-auxiliary-variable"),
        pytest.param(((1,), (-1,)), "INCONSISTENT", None, id="contradictory-clauses"),
        pytest.param((), "AMBIGUOUS", (1, 2), id="unconstrained-characters"),
    ],
)
def test_uniqueness_check(clauses, expected, blocking_clause):
    full_kb = SimpleNamespace(
        clauses=clauses,
        var_map=SimpleNamespace(primary={"A1": 1, "B1": 2}, total_vars=3),
    )
    queries = []

    def solve(cnf, n_vars):
        # A small truth table gives the tests an independent SAT oracle.
        queries.append((cnf, n_vars))
        for assignment in product((False, True), repeat=n_vars):
            if all(
                any(assignment[abs(literal) - 1] == (literal > 0) for literal in clause)
                for clause in cnf
            ):
                return SimpleNamespace(status="SAT", assignment=assignment)
        return SimpleNamespace(status="UNSAT", assignment=None)

    assert uniqueness_check(full_kb, solve=solve) == expected
    expected_queries = [(clauses, 3)]
    if blocking_clause is not None:
        expected_queries.append(((*clauses, blocking_clause), 3))
    assert queries == expected_queries
    assert full_kb.clauses == clauses
