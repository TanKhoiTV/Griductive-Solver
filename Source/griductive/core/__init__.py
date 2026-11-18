"""Engine and puzzle data: the complete puzzle, the hidden solution, the loader (role A).

Two imports matter to the layers upstream:

* ``load_puzzle`` — Boundary 6. The encoder, the GUI and the benchmark all read a puzzle through
  it, so its guarantees are everyone's guarantees.
* ``GameEngine`` — Boundary 1. It holds the hidden solution and hands out a ``PublicState``;
  ``submit_verdict`` is the only transition that reveals a card (ADR-009).

Entailment is injected, not imported: ``core`` may not import ``logic`` (CONTRIBUTING), so the
engine asks an ``EntailmentOracle`` and the entry point supplies one.
"""

from __future__ import annotations

from .contracts import (
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
    VerdictResult,
    primary_order,
    row_major_order,
)
from .engine import EntailmentOracle, GameEngine
from .loader import PuzzleError, load_puzzle, parse_payload, validate_puzzle
from .puzzle import Puzzle

__all__ = [
    "CellInfo",
    "Clue",
    "EntailmentOracle",
    "GameEngine",
    "PublicState",
    "Puzzle",
    "PuzzleError",
    "RevealedCard",
    "VerdictResult",
    "load_puzzle",
    "parse_payload",
    "primary_order",
    "row_major_order",
    "validate_puzzle",
]
