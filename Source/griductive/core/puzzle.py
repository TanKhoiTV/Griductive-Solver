"""The complete puzzle: the public board plus the hidden side (Boundary 1).

A ``Puzzle`` is what the loader produces and the engine consumes. It holds two different kinds
of thing, and keeping them apart is the whole point of Boundary 1:

* the **public board** — grid size, the characters' identities, and which cards start face up.
  This is what ``PublicState`` is built from, and it carries nothing anyone could reason with.
* the **hidden side** — each character's true status and the clue hidden under its card. This is
  reachable only through the engine.

The hidden fields are private on purpose: they are spelled ``_hidden_statuses`` and
``_hidden_clues``, which is what the contract suite's ``HIDDEN_MEMBERS`` scan looks for when it
asserts that ``logic/`` never reads them (issue #2). ``core.engine`` is the one module allowed to
touch them, and it only ever hands out the ``PublicState`` it builds from them.

Nothing here validates: ``core.loader`` does that, and it names the file and the key when it
fails. A ``Puzzle`` that exists is a puzzle that passed every checked rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from .contracts import Cell, CellInfo, Clue, Status


@dataclass(frozen=True)
class Puzzle:
    """One puzzle file, loaded and validated.

    ``cells`` and ``face_up`` are in row-major order, so a reader who iterates them walks the
    board the way §2.2 numbers it. ``face_up`` is exactly ``KB_0``: the cards the engine reveals
    at load.

    The hidden side is typed as ``Mapping`` and wrapped in ``MappingProxyType`` by the loader, so
    a consumer that is handed the puzzle by accident still cannot edit the solution.
    """

    id: str
    name: str
    n: int
    cells: tuple[CellInfo, ...]
    face_up: tuple[Cell, ...]
    _hidden_statuses: Mapping[Cell, Status] = field(default_factory=dict, repr=False)
    _hidden_clues: Mapping[Cell, Clue] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        # The loader passes plain dicts; freeze them here too, so a Puzzle built by hand in a
        # test cannot become a mutable solution either.
        if not isinstance(self._hidden_statuses, MappingProxyType):
            object.__setattr__(
                self, "_hidden_statuses", MappingProxyType(dict(self._hidden_statuses))
            )
        if not isinstance(self._hidden_clues, MappingProxyType):
            object.__setattr__(self, "_hidden_clues", MappingProxyType(dict(self._hidden_clues)))

    @property
    def cell_ids(self) -> tuple[Cell, ...]:
        """Every cell id in row-major order (§2.2)."""
        return tuple(info.id for info in self.cells)

    @property
    def cell_info(self) -> Mapping[Cell, CellInfo]:
        """Identity by cell id, for the engine and the GUI's static labels."""
        return MappingProxyType({info.id: info for info in self.cells})


@dataclass(frozen=True)
class PuzzleDraft:
    """A puzzle straight off disk, before any rule has been checked.

    ``core.loader.parse_payload`` produces this and ``validate`` consumes it. Splitting the two
    is what lets a test build an invalid puzzle in memory instead of writing a broken file for
    every rejection case (issue #3, proposal (b)).

    Everything is raw: ``cells`` is the decoded JSON, and no region has been resolved to cells
    yet, because resolution needs the cell set the same check validates.
    """

    id: str
    name: str
    n: object
    cells: tuple[Mapping[str, object], ...]
    face_up: tuple[object, ...]
    source: str = "<memory>"
