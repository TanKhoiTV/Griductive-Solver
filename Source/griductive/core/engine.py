"""The game engine: the only holder of the hidden solution (Boundary 1).

The engine owns three things the rest of the program may not have: each character's true status,
the clue hidden under each face-down card, and the decision to reveal one. Everything it hands out
is a ``PublicState``, whose type has no field for either, so the forbidden read is unwritable
rather than merely discouraged (§4.1).

**The refusal is the product.** A verdict is ACCEPTED only when the current knowledge base
*entails* it, CONTRADICTED only when the knowledge base entails the opposite, and NOT_PROVABLE
otherwise. Telling the last two apart is graded (§4.1), so the engine never answers from the
hidden solution: a solution is a guess, an entailment is a proof.

That check is injected, not imported. Import direction is one way (``core`` <- ``logic`` <- ...),
so ``core`` cannot call the encoder or DPLL, and it must not grow a second copy of them. The
engine asks an :class:`EntailmentOracle` the one question Boundary 1 needs; ``logic`` supplies the
oracle and ``Source/main.py`` wires it. Tests inject a table.

**One reveal path (ADR-009).** ``submit_verdict`` records the status and flips the card as a
single transition, returning the disclosed clue in ``VerdictResult.revealed``. There is no public
``reveal_clue``: the separate caller-facing operation of the original Boundary 1 sketch is gone,
because two calls can disagree and one transition cannot.

``PublicState``'s three knowledge fields have one reading, and this module fixes it:

* ``revealed`` — every card whose clue is in the knowledge base, in row-major order.
* ``proved`` — every status known for certain: the face-up cards at load, plus each accepted
  verdict. These are the unit clauses of ``KB_t``.
* ``unsolved`` — the cells in neither, row-major, so it is always ``cells - proved``.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from .contracts import (
    Cell,
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
    row_major_order,
)
from .loader import PuzzleError, load_puzzle
from .puzzle import Puzzle

#: The two statuses, so a caller that mistypes one is told here rather than three layers down.
STATUSES: tuple[Status, ...] = ("criminal", "innocent")


@runtime_checkable
class EntailmentOracle(Protocol):
    """What the engine needs to know to answer a verdict (Boundary 2).

    One method, because one question is enough: does the knowledge base described by ``state``
    entail ``cell`` having ``status``? The implementation belongs to ``logic`` — encoder plus
    DPLL — and must read nothing but ``state``, which is all it is given.
    """

    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        """Return whether ``state`` entails ``status`` for ``cell``."""
        raise NotImplementedError


class GameEngine:
    """The engine half of §4.1: load, restart, read the public state, submit one verdict.

    The hidden side is stored under names the contract suite scans for
    (``_hidden_statuses``, ``_hidden_clues``) and is never returned. The class has no ``__repr__``
    carrying state on purpose: a debug print of the engine must not print the solution.
    """

    def __init__(self, puzzle: Puzzle, entailment: EntailmentOracle) -> None:
        self._puzzle = puzzle
        self._entailment = entailment
        self._hidden_statuses: Mapping[Cell, Status] = puzzle._hidden_statuses
        self._hidden_clues: Mapping[Cell, Clue] = puzzle._hidden_clues
        self._order = row_major_order(puzzle.n)
        self._cell_info: Mapping[Cell, CellInfo] = puzzle.cell_info
        self._initial = self._initial_state()
        self._state = self._initial

    @classmethod
    def from_file(cls, path: str | Path, entailment: EntailmentOracle) -> GameEngine:
        """Load a puzzle file and build the engine around it."""
        return cls(load_puzzle(path), entailment)

    # -- reading ---------------------------------------------------------------------------

    def public_state(self) -> PublicState:
        """Everything the agent, the GUI and the benchmark may see (§4.1, Boundary 1)."""
        return self._state

    def unsolved_cells(self) -> tuple[Cell, ...]:
        """The cells still waiting for a proved verdict, in row-major order (§2.2)."""
        return self._state.unsolved

    @property
    def puzzle_id(self) -> str:
        """The puzzle's id, for the benchmark's ``RunResult.puzzle_id`` (§4.5)."""
        return self._puzzle.id

    # -- transitions -----------------------------------------------------------------------

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        """Judge one verdict and, if accepted, flip the card as the same transition (ADR-009).

        Returns ACCEPTED with the disclosed clue in ``revealed``, or one of the two rejection
        kinds with the state untouched. Both rejections carry no status, because the board did
        not move.
        """
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
        if cell not in self._cell_info:
            raise ValueError(f"{cell!r} is not a cell of puzzle {self._puzzle.id!r}")
        if cell in dict(self._state.proved):
            # ADR-009: the reveal happens on acceptance and only there. A second call would be a
            # second reveal path, not an extra check, so it is refused loudly instead of
            # silently returning ACCEPTED.
            raise ValueError(f"{cell!r} is already proved; a cell is revealed exactly once")

        opposite: Status = "innocent" if status == "criminal" else "criminal"
        if self._entailment.entails(self._state, cell, opposite):
            return VerdictResult(cell=cell, verdict="CONTRADICTED")
        if not self._entailment.entails(self._state, cell, status):
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

        clue = self._hidden_clues[cell]
        entry: tuple[Cell, Status] = (cell, status)
        proved = (*self._state.proved, entry)
        revealed = (*self._state.revealed, RevealedCard(cell=cell, status=status, clue=clue))
        self._state = PublicState(
            n=self._state.n,
            cells=self._state.cells,
            revealed=revealed,
            proved=proved,
            unsolved=tuple(c for c in self._state.unsolved if c != cell),
        )
        return VerdictResult(cell=cell, verdict="ACCEPTED", status=status, revealed=clue)

    def restart(self) -> PublicState:
        """Return to ``KB_0``: the face-up cards only, and the same state object every time."""
        self._state = self._initial
        return self._state

    def load_puzzle(self, source: Puzzle | str | Path) -> PublicState:
        """Replace the puzzle with a loaded one, a file path, or a parsed ``Puzzle``.

        A ``PublicState`` is not accepted: the engine needs the hidden side to run, and a caller
        that only holds a snapshot is asking to watch, not to play.
        """
        puzzle = load_puzzle(source) if isinstance(source, (str, Path)) else source
        if not isinstance(puzzle, Puzzle):
            raise PuzzleError(
                "<load>",
                "",
                "load_puzzle expects a Puzzle or a puzzle file path, "
                f"not {type(source).__name__}",
            )
        self._puzzle = puzzle
        self._hidden_statuses = puzzle._hidden_statuses
        self._hidden_clues = puzzle._hidden_clues
        self._order = row_major_order(puzzle.n)
        self._cell_info = puzzle.cell_info
        self._initial = self._initial_state()
        self._state = self._initial
        return self._state

    # -- the initial state -----------------------------------------------------------------

    def _initial_state(self) -> PublicState:
        """Build ``KB_0``: exactly the face-up cards of ``Puzzle.face_up`` (§2.1, ADR-003).

        A face-up card is revealed *and* proved: the clue it shows is in the knowledge base, and
        its status is one of the units, because the board showed both.
        """
        face_up = set(self._puzzle.face_up)
        revealed = tuple(
            RevealedCard(
                cell=cell,
                status=self._hidden_statuses[cell],
                clue=self._hidden_clues[cell],
            )
            for cell in self._order
            if cell in face_up
        )
        proved: tuple[tuple[Cell, Status], ...] = tuple(
            (card.cell, card.status) for card in revealed
        )
        return PublicState(
            n=self._puzzle.n,
            cells=self._puzzle.cells,
            revealed=revealed,
            proved=proved,
            unsolved=tuple(cell for cell in self._order if cell not in face_up),
        )
