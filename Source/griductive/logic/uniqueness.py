"""Check the solution count of a complete clue set using ADR-008."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable

    from griductive.core.contracts import EncodedKB, SATResult

UniquenessResult = Literal["UNIQUE", "AMBIGUOUS", "INCONSISTENT"]


def uniqueness_check(
    full_kb: EncodedKB,
    *,
    solve: Callable[[tuple[tuple[int, ...], ...], int], SATResult],
) -> UniquenessResult:
    """Validate CNF of the complete clue set using the Boundary 2 SAT solver.

    Inconsistent input takes one SAT call. Otherwise a second call checks
    for a different assignment of character statuses.
    """
    n_vars = full_kb.var_map.total_vars
    first = solve(full_kb.clauses, n_vars)
    if first.status == "UNSAT":
        return "INCONSISTENT"

    assignment = first.assignment
    if assignment is None:
        raise ValueError("SAT solver returned SAT without an assignment")

    # Block the character assignment across all possible auxiliary completions.
    blocking_clause = tuple(
        -variable if assignment[variable - 1] else variable
        for variable in full_kb.var_map.primary.values()
    )
    second = solve((*full_kb.clauses, blocking_clause), n_vars)
    return "UNIQUE" if second.status == "UNSAT" else "AMBIGUOUS"
