"""The frozen v1 contract: every shape the layers share, defined once.

Rules live in ``docs/role-split-and-boundaries.md``. This module holds shapes and the two
deterministic orders, and nothing else. Behaviour lives beside its owner: the engine in
``core/engine.py``, the encoder in ``logic/``, the solver in ``logic/dpll.py``, the harness in
``bench/``.

Import direction is one way: ``core`` <- ``logic`` <- ``bench`` <- ``gui``. Each type below is
declared here and imported everywhere else, and the contract tests assert that.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

# A cell id: column letter plus row number, uppercase, no separator (§2.1). "C2" is column C,
# row 2. The whole program spells a cell this way, including the puzzle files (ADR-003).
Cell = str

# A character's status, hidden until proved.
Status = Literal["criminal", "innocent"]

# What a submitted verdict is told (§4.1). A rejected verdict changes nothing, so the two
# rejection kinds carry no state.
Verdict = Literal["ACCEPTED", "NOT_PROVABLE", "CONTRADICTED"]

# What one solver call reports (§4.3).
SATStatus = Literal["SAT", "UNSAT"]

# How a measured run ended (§4.5). Every one of these is an outcome, never an exception.
RunStatus = Literal["solved", "unknown", "inconsistent", "timeout", "error"]

# The six core clue templates (§3.2): "fact", "same", "different", "exactly", "at_least",
# "at_most". An extension adds its own kind (ADR-004), so this is a plain string.
ClueKind = str


@dataclass(frozen=True)
class CellInfo:
    """A character's public identity.

    No status and no clue: an agent that could read either would not need to reason (§4.1).
    """

    id: Cell
    name: str
    profession: str


@dataclass(frozen=True)
class Clue:
    """One revealed statement, already resolved by the loader.

    ``id`` equals the id of the cell hiding the clue, since a cell holds exactly one. The trace
    records these ids (§4.4).

    ``region_cells`` is the cells this clue references or counts, resolved in row-major order:
    one cell for a fact, two for same and different, the whole region for the counting kinds.
    The GUI highlights exactly this tuple (Boundary 4), so no view re-derives a region.

    ``status`` belongs to facts, ``k`` to the counting kinds, and ``payload`` carries an
    extension's own fields verbatim. The six core kinds use no payload. Each extension kind's
    keys are defined by ADR-004 and validated by the loader against the kind, so this contract
    does not enumerate them and adding an extension never edits this file.
    """

    id: str
    kind: ClueKind
    region_cells: tuple[Cell, ...]
    status: Status | None = None
    k: int | None = None
    payload: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class RevealedCard:
    """A card that has flipped, with the status it proved and the clue it disclosed."""

    cell: Cell
    status: Status
    clue: Clue


@dataclass(frozen=True)
class PublicState:
    """Everything the Logic Agent may see (§4.1, Boundary 1).

    Revealed cards and proved verdicts only. There is deliberately no field for a hidden status
    or an unrevealed clue, so the forbidden read is not merely discouraged, it is unwritable.
    The engine builds this; the agent and the GUI consume it.
    """

    n: int
    cells: tuple[CellInfo, ...]
    revealed: tuple[RevealedCard, ...]
    proved: tuple[tuple[Cell, Status], ...]
    unsolved: tuple[Cell, ...]


# ADR-009 may add `revealed: Clue | None` here if Auto Solve is to have exactly one reveal
# path. That decision is issue #15, and it has to land before this type is frozen.
@dataclass(frozen=True)
class VerdictResult:
    """What one submitted verdict produced (§4.1).

    ``status`` is set only when the verdict is ACCEPTED. The two rejection kinds leave the game
    state unchanged, so neither carries one.

    ``revealed`` is the clue revealed by the Engine on an ACCEPTED verdict. It is ``None`` on
    both rejection outcomes. See ADR-009.
    """

    cell: Cell
    verdict: Verdict
    status: Status | None = None
    revealed: Clue | None = None


@dataclass(frozen=True)
class VarMap:
    """The deterministic character-to-variable mapping (§3.1).

    ``primary`` is 1-based and assigned in alphabetical display-name order (§2.1), which
    ``primary_order`` below fixes. Auxiliary variables start at ``aux_start`` and are counted
    separately, so no reader confuses one for a character.

    The polarity of a primary variable is fixed: ``x_c = 1`` (true) means character ``c`` is
    CRIMINAL, and ``x_c = 0`` means INNOCENT. Every layer agrees on this convention today:
    ``encode_fact`` maps ``"criminal"`` to the positive literal (``logic/binary.py``), the
    Agent assumes ``+x_c`` when testing criminal and ``-x_c`` when testing innocent
    (``logic/agent.py``), and report §2 states ``x_c = 1 ⟺ CRIMINAL``
    (``Report/sections/02-problem-formulation.tex``). This docstring is the authoritative
    record, so future encoders, semantic evaluators, benchmarks, and report derivations
    cannot silently guess the opposite sign.
    """

    primary: Mapping[Cell, int]
    aux_start: int
    total_vars: int


@dataclass(frozen=True)
class EncodedKB:
    """The knowledge base at step t, as CNF (§4.2).

    ``clauses`` hold 1-based signed integers. Units passed as assumptions are not part of this
    record and must not inflate ``clause_count`` (Boundary 2).
    """

    var_map: VarMap
    clauses: tuple[tuple[int, ...], ...]
    primary_vars: int
    aux_vars: int
    clause_count: int


@dataclass(frozen=True)
class SatStats:
    """What one solver call recorded for itself (§4.3)."""

    decisions: int
    propagations: int
    backtracks: int
    runtime_s: float


@dataclass(frozen=True)
class SATResult:
    """One solver call (§4.3).

    ``assignment[i - 1]`` is the value of variable ``i``, because variables are 1-based. It is
    ``None`` when the result is UNSAT.
    """

    status: SATStatus
    assignment: tuple[bool, ...] | None
    stats: SatStats


@dataclass(frozen=True)
class SatQuery:
    """One entailment query, recorded so the trace shows why a verdict was taken (§4.4)."""

    cell: Cell
    assumed: Status
    result: SATStatus


@dataclass(frozen=True)
class KbCounts:
    """The knowledge base size at one step, so the report's per-step table needs no rework."""

    primary_vars: int
    aux_vars: int
    clause_count: int


@dataclass(frozen=True)
class DeductionStep:
    """One step of the deduction loop (§4.4).

    ``verdict`` is ``None`` on a step that proved nothing, and ``newly_revealed_clue`` is
    ``None`` on the last step of a solve, where no card is left to flip.
    """

    step: int
    active_clue_ids: tuple[str, ...]
    sat_queries: tuple[SatQuery, ...]
    verdict: tuple[Cell, Status] | None
    newly_revealed_clue: Clue | None
    kb_counts: KbCounts


@dataclass(frozen=True)
class RunCounts:
    """Every counter one measured run produces (§4.5, Boundary 5).

    No defaults anywhere: a missing metric fails loudly instead of being zero-filled, which is
    how a benchmark table acquires a row of zeroes nobody can explain.
    """

    primary_vars: int
    aux_vars: int
    clauses: int
    sat_calls: int
    decisions: int
    propagations: int
    backtracks: int
    deduction_steps: int
    reveal_waves: int
    runtime_s: float


@dataclass(frozen=True)
class RunResult:
    """One puzzle run, including the runs that failed (§4.5).

    ``counts`` is ``None`` only when ``status`` is ``error``. A run that raised has no honest
    counters, and a zero-filled record would print a measured zero where Boundary 5 requires a
    dash. Every other status carries a full record.

    An ``error`` status carries ``error_message``; every other status leaves it ``None``.
    """

    puzzle_id: str
    status: RunStatus
    counts: RunCounts | None
    error_message: str | None


def primary_order(cells: Iterable[CellInfo]) -> tuple[Cell, ...]:
    """The variable order: characters alphabetically by display name (§2.1).

    Takes one entry per cell, so a 3x3 puzzle passes nine characters and gets nine ids back.
    The encoder assigns primary variables 1..n along this tuple.

    It returns the same cells ``row_major_order(n)`` returns, in a different order, which is
    the whole point: one board, two orders. Display names are unique within a puzzle and the
    loader rejects one where they are not (ADR-003), so this order is total.
    """
    return tuple(info.id for info in sorted(cells, key=lambda info: info.name))


def row_major_order(n: int) -> tuple[Cell, ...]:
    """The deduction order: rows top to bottom, columns left to right (§2.2).

    Returns all ``n * n`` cell ids, and they are the same cells ``primary_order`` orders by
    display name.

    When several characters are forced, the agent takes the first in this order. It is **not**
    the order ``primary_order`` returns, and the two must never be conflated: the variable index
    follows the name, the next verdict follows the board.
    """
    return tuple(
        f"{chr(ord('A') + col)}{row}" for row in range(1, n + 1) for col in range(n)
    )
