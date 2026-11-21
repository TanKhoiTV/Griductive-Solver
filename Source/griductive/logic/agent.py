"""Forced-move deduction from the current public state."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from griductive.core.contracts import (
    Cell,
    DeductionStep,
    EncodedKB,
    KbCounts,
    PublicState,
    SatQuery,
    SATResult,
    Status,
    VerdictResult,
    row_major_order,
)
from griductive.logic.trace import trace_to_dicts

Classification = Literal["CRIMINAL", "INNOCENT", "UNKNOWN"]
Inconsistent = Literal["INCONSISTENT"]
SolveOutcome = Literal["solved", "unknown", "inconsistent", "NOT_PROVABLE", "CONTRADICTED"]
Encode = Callable[[PublicState], EncodedKB]
SatSolve = Callable[[tuple[tuple[int, ...], ...], int, tuple[int, ...]], SATResult]
OnStep = Callable[[DeductionStep, PublicState], None]


@dataclass(frozen=True)
class HintResult:
    """A public-only hint, with an explicit outcome even when no move is available."""

    outcome: Literal["FORCED", "SOLVED", "UNKNOWN", "INCONSISTENT"]
    cell: Cell | None = None
    status: Status | None = None


class PublicGameEngine(Protocol):
    """The operations the Agent needs from the Engine."""

    def public_state(self) -> PublicState: ...

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult: ...


class LogicAgent:
    def __init__(self, encode: Encode, solve_sat: SatSolve) -> None:
        self._encode = encode
        self._solve_sat = solve_sat
        self._trace: list[DeductionStep] = []

    @property
    def trace(self) -> tuple[DeductionStep, ...]:
        """Accepted steps from the latest solve, in execution order."""
        return tuple(self._trace)

    def trace_as_dicts(self) -> list[dict[str, object]]:
        """Return a detached, JSON-ready copy for the report or GUI (Boundary 3)."""
        return trace_to_dicts(self._trace)

    def classify(self, state: PublicState) -> dict[Cell, Classification] | Inconsistent:
        """Classify each unresolved cell, unless the current knowledge is inconsistent."""
        _, classifications, _ = self._analyze(state)
        return classifications

    def next_forced(self, state: PublicState) -> tuple[Cell, Status] | Inconsistent | None:
        """Return the first forced verdict in row-major order."""
        classifications = self.classify(state)
        if classifications == "INCONSISTENT":
            return classifications
        return self._first_forced(classifications)

    def hint(self, state: PublicState) -> HintResult:
        """Find a forced character without revealing or changing a card (ADR-007).

        UNKNOWN diagnoses a stalled puzzle: valid no-guess puzzles must have a
        forced verdict while unresolved cells remain. Never guess to hide that bug.
        """
        forced = self.next_forced(state)
        if forced == "INCONSISTENT":
            return HintResult("INCONSISTENT")
        if forced is not None:
            cell, status = forced
            return HintResult("FORCED", cell, status)
        return HintResult("UNKNOWN" if state.unsolved else "SOLVED")

    def solve(self, engine: PublicGameEngine, *, on_step: OnStep | None = None) -> SolveOutcome:
        """Submit forced verdicts until solved or blocked, following ADR-009."""
        self._trace.clear()
        state = engine.public_state()
        step = 1
        while True:
            kb, classifications, queries = self._analyze(state)
            if classifications == "INCONSISTENT":
                return "inconsistent"
            if not classifications:
                return "solved"
            forced = self._first_forced(classifications)
            if forced is None:
                return "unknown"

            cell, status = forced
            result = engine.submit_verdict(cell, status)
            if result.verdict != "ACCEPTED":
                return result.verdict

            next_state = engine.public_state()
            if cell in next_state.unsolved or result.revealed is None:
                raise RuntimeError(f"Engine accepted {cell} without revealing its card")

            event = DeductionStep(
                step=step,
                active_clue_ids=tuple(card.clue.id for card in state.revealed),
                sat_queries=queries,
                verdict=forced,
                newly_revealed_clue=result.revealed,
                kb_counts=KbCounts(kb.primary_vars, kb.aux_vars, kb.clause_count),
            )
            self._trace.append(event)
            if on_step is not None:
                on_step(event, next_state)
            state = next_state
            step += 1

    def _analyze(
        self, state: PublicState
    ) -> tuple[EncodedKB, dict[Cell, Classification] | Inconsistent, tuple[SatQuery, ...]]:
        kb = self._encode(state)
        clauses, n_vars = kb.clauses, kb.var_map.total_vars
        if self._solve_sat(clauses, n_vars, ()).status == "UNSAT":
            return kb, "INCONSISTENT", ()

        unresolved = set(state.unsolved)
        classifications: dict[Cell, Classification] = {}
        queries: list[SatQuery] = []
        for cell in row_major_order(state.n):
            if cell not in unresolved:
                continue

            variable = kb.var_map.primary[cell]
            assume_innocent = self._solve_sat(clauses, n_vars, (-variable,)).status
            assume_criminal = self._solve_sat(clauses, n_vars, (variable,)).status
            queries.append(SatQuery(cell, "innocent", assume_innocent))
            queries.append(SatQuery(cell, "criminal", assume_criminal))
            if assume_innocent == "UNSAT":
                classifications[cell] = "CRIMINAL"
            elif assume_criminal == "UNSAT":
                classifications[cell] = "INNOCENT"
            else:
                classifications[cell] = "UNKNOWN"
        return kb, classifications, tuple(queries)

    @staticmethod
    def _first_forced(classifications: dict[Cell, Classification]) -> tuple[Cell, Status] | None:
        # _analyze creates the mapping in row-major order.
        for cell, classification in classifications.items():
            if classification == "CRIMINAL":
                return cell, "criminal"
            if classification == "INNOCENT":
                return cell, "innocent"
        return None
