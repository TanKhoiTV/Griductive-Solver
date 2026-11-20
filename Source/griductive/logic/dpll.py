"""DPLL SAT Solver for Griductive Solver.

Implements the Davis-Putnam-Logemann-Loveland (DPLL) procedure
as specified in CSC14003 Project 2 (§4.3), Boundary 2, and ADR-006:
1. Unit propagation
2. Conflict detection
3. Deterministic variable selection per ADR-006
4. Recursive branching and backtracking
5. Returns SAT with complete assignment, or UNSAT
6. Records statistics: decisions, propagations, backtracks, and runtime
7. Supports temporary assumptions with zero state leakage between calls.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from griductive.core.contracts import SATResult, SatStats


@dataclass
class _SearchCounters:
    """Mutable internal counters accumulated during DPLL search."""

    decisions: int = 0
    propagations: int = 0
    backtracks: int = 0

    def to_sat_stats(self, runtime_s: float) -> SatStats:
        return SatStats(
            decisions=self.decisions,
            propagations=self.propagations,
            backtracks=self.backtracks,
            runtime_s=runtime_s,
        )


class DPLLSolver:
    """Stateless hand-crafted DPLL SAT solver complying with §4.3, Boundary 2, and ADR-006."""

    def solve(
        self,
        clauses: Sequence[Sequence[int]],
        num_vars: int | None = None,
        assumptions: Sequence[int] = (),
        variable_order: Literal["lowest_index", "static_frequency"] = "lowest_index",
    ) -> SATResult:
        """Solve a CNF formula with optional assumptions.

        Parameters
        ----------
        clauses : Sequence[Sequence[int]]
            Collection of CNF clauses, where each clause is a sequence of non-zero integer literals.
        num_vars : int | None
            Total number of variables (1-indexed). If None, inferred as max variable id
            in clauses/assumptions.
        assumptions : Sequence[int]
            Temporary unit literals assumed for this solve invocation only.
        variable_order : 'lowest_index' | 'static_frequency'
            Strategy to select unassigned variable when branching (per ADR-006).

        Returns
        -------
        SATResult
            'SAT' with complete tuple assignment (1-indexed via ``assignment[i - 1]``),
            or 'UNSAT', accompanied by SatStats. In SatStats, ``backtracks`` counts once
            per failed decision branch (retracting both the decision and its propagated units).
        """
        start_time = time.perf_counter()
        stats = _SearchCounters()

        # Normalize clauses: preserve source literal order via dict.fromkeys (ADR-006)
        # and drop tautologies (clauses containing both lit and -lit).
        normalized_clauses: list[list[int]] = []
        inferred_max_var = 0

        for raw_c in clauses:
            clause = list(dict.fromkeys(raw_c))
            lits_set = set(clause)
            if any(-lit in lits_set for lit in clause):
                continue
            for lit in clause:
                v = abs(lit)
                inferred_max_var = max(inferred_max_var, v)
            normalized_clauses.append(clause)

        for lit in assumptions:
            v = abs(lit)
            inferred_max_var = max(inferred_max_var, v)

        total_vars = num_vars if num_vars is not None else inferred_max_var

        # If there are empty clauses initially, formula is immediately UNSAT
        if any(len(c) == 0 for c in normalized_clauses):
            runtime_s = time.perf_counter() - start_time
            return SATResult(status="UNSAT", assignment=None, stats=stats.to_sat_stats(runtime_s))

        # Static frequency ranking if requested (ADR-006)
        ranked_vars: list[int] | None = None
        if variable_order == "static_frequency":
            freq: dict[int, int] = {v: 0 for v in range(1, total_vars + 1)}
            for c in normalized_clauses:
                for lit in c:
                    freq[abs(lit)] = freq.get(abs(lit), 0) + 1
            # Sort by descending frequency, ties broken by lowest index
            ranked_vars = sorted(range(1, total_vars + 1), key=lambda v: (-freq.get(v, 0), v))

        # Assignment state: None = unassigned, True / False
        # Index 0 unused, 1..total_vars
        assignment: list[bool | None] = [None] * (total_vars + 1)
        trail: list[int] = []

        # Apply assumptions directly as initial trail assignments (Boundary 2)
        for asm in assumptions:
            v = abs(asm)
            val = asm > 0
            if assignment[v] is not None:
                if assignment[v] != val:
                    # Contradictory assumptions: immediate UNSAT
                    runtime_s = time.perf_counter() - start_time
                    return SATResult(
                        status="UNSAT",
                        assignment=None,
                        stats=stats.to_sat_stats(runtime_s),
                    )
                # Redundant assumption, already set
                continue
            assignment[v] = val
            trail.append(asm)

        # Initial unit propagation
        if not self._unit_propagate(normalized_clauses, assignment, trail, stats):
            runtime_s = time.perf_counter() - start_time
            return SATResult(status="UNSAT", assignment=None, stats=stats.to_sat_stats(runtime_s))

        # Recursive DPLL search
        is_sat = self._dpll_search(
            normalized_clauses,
            assignment,
            trail,
            total_vars,
            stats,
            variable_order,
            ranked_vars,
        )

        runtime_s = time.perf_counter() - start_time

        if is_sat:
            # Construct complete assignment (§4.3, contract: assignment[i - 1] for variable i).
            # At this point _is_all_clauses_satisfied holds, so any variable still None appears
            # in no unsatisfied clause; defaulting it to True cannot falsify any clause.
            final_assignment: tuple[bool, ...] = tuple(
                True if assignment[v] is None else bool(assignment[v])
                for v in range(1, total_vars + 1)
            )
            return SATResult(
                status="SAT",
                assignment=final_assignment,
                stats=stats.to_sat_stats(runtime_s),
            )
        return SATResult(status="UNSAT", assignment=None, stats=stats.to_sat_stats(runtime_s))

    def _unit_propagate(
        self,
        clauses: list[list[int]],
        assignment: list[bool | None],
        trail: list[int],
        stats: _SearchCounters,
    ) -> bool:
        """Perform unit propagation until fixpoint.

        Returns True if quiescent without conflict; False if conflict encountered.
        """
        while True:
            unit_found = False
            for clause in clauses:
                num_unassigned = 0
                last_unassigned_lit = 0
                clause_satisfied = False

                for lit in clause:
                    v = abs(lit)
                    val = assignment[v]
                    if val is None:
                        num_unassigned += 1
                        last_unassigned_lit = lit
                    elif (lit > 0 and val is True) or (lit < 0 and val is False):
                        clause_satisfied = True
                        break

                if clause_satisfied:
                    continue

                if num_unassigned == 0:
                    # All literals in this clause evaluated to False -> CONFLICT!
                    return False

                if num_unassigned == 1:
                    # Exactly one unassigned literal remaining -> forced unit!
                    v = abs(last_unassigned_lit)
                    assignment[v] = last_unassigned_lit > 0
                    trail.append(last_unassigned_lit)
                    stats.propagations += 1
                    unit_found = True
                    break

            if not unit_found:
                break

        return True

    def _select_variable(
        self,
        assignment: list[bool | None],
        total_vars: int,
        variable_order: Literal["lowest_index", "static_frequency"],
        ranked_vars: list[int] | None,
    ) -> int | None:
        """Select next unassigned variable deterministically per ADR-006."""
        if variable_order == "static_frequency" and ranked_vars is not None:
            for v in ranked_vars:
                if assignment[v] is None:
                    return v
            return None

        # Default per ADR-006: Lowest-index unassigned variable
        for v in range(1, total_vars + 1):
            if assignment[v] is None:
                return v
        return None

    def _is_all_clauses_satisfied(
        self,
        clauses: list[list[int]],
        assignment: list[bool | None],
    ) -> bool:
        for clause in clauses:
            sat = False
            for lit in clause:
                v = abs(lit)
                val = assignment[v]
                if val is not None and ((lit > 0 and val is True) or (lit < 0 and val is False)):
                    sat = True
                    break
            if not sat:
                return False
        return True

    def _dpll_search(
        self,
        clauses: list[list[int]],
        assignment: list[bool | None],
        trail: list[int],
        total_vars: int,
        stats: _SearchCounters,
        variable_order: Literal["lowest_index", "static_frequency"],
        ranked_vars: list[int] | None,
    ) -> bool:
        """Recursive DPLL search with backtracking."""
        if self._is_all_clauses_satisfied(clauses, assignment):
            return True

        # Deterministic variable selection follows ADR-006
        var = self._select_variable(assignment, total_vars, variable_order, ranked_vars)
        if var is None:
            return self._is_all_clauses_satisfied(clauses, assignment)

        stats.decisions += 1

        # Branch 1: Try var = True (positive literal +var)
        branch_1_checkpoint = len(trail)
        assignment[var] = True
        trail.append(var)

        if self._unit_propagate(
            clauses, assignment, trail, stats
        ) and self._dpll_search(
            clauses,
            assignment,
            trail,
            total_vars,
            stats,
            variable_order,
            ranked_vars,
        ):
            return True

        # Backtrack Branch 1
        stats.backtracks += 1
        while len(trail) > branch_1_checkpoint:
            lit = trail.pop()
            assignment[abs(lit)] = None

        # Branch 2: Try var = False (negative literal -var)
        branch_2_checkpoint = len(trail)
        assignment[var] = False
        trail.append(-var)

        if self._unit_propagate(
            clauses, assignment, trail, stats
        ) and self._dpll_search(
            clauses,
            assignment,
            trail,
            total_vars,
            stats,
            variable_order,
            ranked_vars,
        ):
            return True

        # Backtrack Branch 2
        stats.backtracks += 1
        while len(trail) > branch_2_checkpoint:
            lit = trail.pop()
            assignment[abs(lit)] = None

        return False


def solve(
    cnf: Sequence[Sequence[int]],
    n_vars: int | None = None,
    assumptions: Sequence[int] = (),
    variable_order: Literal["lowest_index", "static_frequency"] = "lowest_index",
) -> SATResult:
    """Convenience functional interface matching Boundary 2 specification."""
    solver = DPLLSolver()
    return solver.solve(
        cnf, num_vars=n_vars, assumptions=assumptions, variable_order=variable_order
    )
