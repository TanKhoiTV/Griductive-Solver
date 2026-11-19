"""Engine tests: the three verdict outcomes, the single reveal path, and Boundary 1.

The entailment oracle is injected, so these tests decide what is "proved" with a table instead of
an encoder that does not exist yet. That is exactly how ``Source/main.py`` will wire the real one,
and it keeps ``core`` free of ``logic`` (import direction, CONTRIBUTING).
"""

from __future__ import annotations

import json

import pytest

from griductive.core.contracts import (
    Cell,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.core.engine import EntailmentOracle, GameEngine
from griductive.core.loader import PuzzleError, parse_payload, validate_puzzle
from griductive.core.puzzle import Puzzle


class TableOracle:
    """An entailment oracle that answers from a fixed set of proved literals.

    It also records every state it is asked about, so a test can assert the agent side of
    Boundary 1: the engine hands out a ``PublicState`` and nothing else.
    """

    def __init__(self, forced: set[tuple[Cell, Status]] | None = None) -> None:
        self.forced = forced or set()
        self.questions: list[tuple[Cell, Status, PublicState]] = []

    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        self.questions.append((cell, status, state))
        return (cell, status) in self.forced


def payload() -> dict[str, object]:
    """A 2x2 puzzle with one card face up (``A1``), the way the loader receives one."""
    return {
        "id": "tiny",
        "name": "Tiny Board",
        "n": 2,
        "face_up": ["A1"],
        "cells": [
            {
                "id": "A1",
                "name": "Alice",
                "profession": "Doctor",
                "status": "innocent",
                "clue": {"type": "same", "a": "A1", "b": "B1"},
            },
            {
                "id": "B1",
                "name": "Bob",
                "profession": "Judge",
                "status": "criminal",
                "clue": {"type": "fact", "cell": "A2", "status": "criminal"},
            },
            {
                "id": "A2",
                "name": "Cara",
                "profession": "Baker",
                "status": "innocent",
                "clue": {"type": "exactly", "k": 1, "region": {"type": "row", "index": 2}},
            },
            {
                "id": "B2",
                "name": "Dan",
                "profession": "Guard",
                "status": "innocent",
                "clue": {"type": "at_most", "k": 1, "region": {"type": "column", "letter": "B"}},
            },
        ],
    }


def puzzle() -> Puzzle:
    return validate_puzzle(parse_payload(payload()))


def engine(forced: set[tuple[Cell, Status]] | None = None) -> tuple[GameEngine, TableOracle]:
    oracle = TableOracle(forced)
    return GameEngine(puzzle(), oracle), oracle


# -- KB_0 ------------------------------------------------------------------------------------


def test_the_initial_state_is_kb0_the_face_up_cards_only() -> None:
    game, _ = engine()

    state = game.public_state()

    assert state.n == 2
    assert [info.id for info in state.cells] == ["A1", "B1", "A2", "B2"]
    assert [(card.cell, card.status) for card in state.revealed] == [("A1", "innocent")]
    # A face-up card is proved as well as revealed: the board showed its status and its clue.
    assert state.proved == (("A1", "innocent"),)
    # unsolved is the complement, in row-major order.
    assert state.unsolved == ("B1", "A2", "B2")
    assert game.unsolved_cells() == ("B1", "A2", "B2")


def test_the_engine_reports_its_puzzle_id_for_the_benchmark() -> None:
    game, _ = engine()

    assert game.puzzle_id == "tiny"


# -- the three outcomes ----------------------------------------------------------------------


def test_an_entailed_verdict_is_accepted_and_reveals_the_card() -> None:
    game, _ = engine({("B1", "criminal")})

    result = game.submit_verdict("B1", "criminal")

    assert result == VerdictResult(
        cell="B1",
        verdict="ACCEPTED",
        status="criminal",
        revealed=game.public_state().revealed[-1].clue,
    )
    revealed = result.revealed
    assert revealed is not None
    assert revealed.id == "B1", "the clue under B1's card, revealed by the accepted verdict"

    state = game.public_state()
    assert state.proved == (("A1", "innocent"), ("B1", "criminal"))
    assert [card.cell for card in state.revealed] == ["A1", "B1"]
    assert state.unsolved == ("A2", "B2"), "one accepted verdict removes exactly one cell"


def test_a_verdict_that_is_not_entailed_is_not_provable_and_changes_nothing() -> None:
    game, _ = engine()
    before = game.public_state()

    result = game.submit_verdict("B1", "criminal")

    assert result.verdict == "NOT_PROVABLE"
    assert result.status is None
    assert result.revealed is None
    assert game.public_state() is before, "a rejected verdict must leave the board untouched"


def test_a_verdict_whose_opposite_is_entailed_is_contradicted() -> None:
    game, _ = engine({("B1", "innocent")})
    before = game.public_state()

    result = game.submit_verdict("B1", "criminal")

    assert result.verdict == "CONTRADICTED"
    assert result.status is None
    assert result.revealed is None
    assert game.public_state() is before


def test_contradiction_is_checked_before_acceptance() -> None:
    # An inconsistent knowledge base forces both statuses; the board must refuse, not accept.
    game, _ = engine({("B1", "innocent"), ("B1", "criminal")})

    assert game.submit_verdict("B1", "criminal").verdict == "CONTRADICTED"


def test_the_oracle_is_asked_about_the_public_state_and_nothing_else() -> None:
    game, oracle = engine({("B1", "criminal")})

    game.submit_verdict("B1", "criminal")

    # The contradiction check comes first: the engine asks about the opposite status before it
    # will accept the one it was handed.
    assert [(cell, status) for cell, status, _ in oracle.questions] == [
        ("B1", "innocent"),
        ("B1", "criminal"),
    ]
    asked_state = oracle.questions[0][2]
    assert isinstance(asked_state, PublicState)
    # Boundary 1: the state carries the three knowledge fields and no hidden fourth.
    assert set(vars(asked_state)) == {"n", "cells", "revealed", "proved", "unsolved"}


def test_the_engine_satisfies_the_entailment_protocol() -> None:
    game, oracle = engine()

    assert isinstance(oracle, EntailmentOracle)
    assert isinstance(game.public_state(), PublicState)


# -- ADR-009: one reveal path ----------------------------------------------------------------


def test_a_cell_is_revealed_exactly_once() -> None:
    game, _ = engine({("B1", "criminal")})
    game.submit_verdict("B1", "criminal")

    with pytest.raises(ValueError, match="already proved"):
        game.submit_verdict("B1", "criminal")


def test_the_engine_has_no_public_reveal_operation() -> None:
    # ADR-009 replaced the caller-facing reveal of the Boundary 1 sketch with the transition.
    assert not hasattr(GameEngine, "reveal_clue")


def test_a_rejection_never_reveals_a_clue() -> None:
    not_provable, _ = engine()
    contradicted, _ = engine({("B1", "innocent")})

    for game, verdict in ((not_provable, "NOT_PROVABLE"), (contradicted, "CONTRADICTED")):
        before = game.public_state()
        result = game.submit_verdict("B1", "criminal")
        assert result.verdict == verdict
        assert result.status is None
        assert result.revealed is None
        assert game.public_state() is before


# -- inputs the engine refuses ---------------------------------------------------------------


def test_a_cell_that_is_not_on_the_board_is_rejected() -> None:
    game, _ = engine()

    with pytest.raises(ValueError, match="not a cell"):
        game.submit_verdict("Z9", "criminal")


def test_a_status_outside_the_two_spellings_is_rejected() -> None:
    game, _ = engine()

    with pytest.raises(ValueError, match="status must be one of"):
        game.submit_verdict("B1", "guilty")  # type: ignore[arg-type]


# -- restart and load ------------------------------------------------------------------------


def test_restart_returns_to_kb0() -> None:
    game, _ = engine({("B1", "criminal")})
    kb0 = game.public_state()
    game.submit_verdict("B1", "criminal")

    assert game.restart() is kb0
    assert game.public_state().unsolved == ("B1", "A2", "B2")


def test_load_puzzle_replaces_the_board() -> None:
    game, _ = engine()
    other = payload()
    other["id"] = "other"
    other["face_up"] = ["B2"]

    state = game.load_puzzle(validate_puzzle(parse_payload(other)))

    assert game.puzzle_id == "other"
    assert [card.cell for card in state.revealed] == ["B2"]
    assert state.unsolved == ("A1", "B1", "A2")


def test_load_puzzle_accepts_a_file_path(tmp_path) -> None:
    game, _ = engine()
    other = payload()
    other["id"] = "from-disk"
    path = tmp_path / "other.json"
    path.write_text(json.dumps(other), encoding="utf-8")

    game.load_puzzle(path)

    assert game.puzzle_id == "from-disk"


def test_load_puzzle_refuses_a_public_state() -> None:
    game, _ = engine()

    # The engine needs the hidden side to run; a snapshot is for watching, not for playing.
    with pytest.raises(PuzzleError, match="expects a Puzzle or a puzzle file path"):
        game.load_puzzle(game.public_state())  # type: ignore[arg-type]


# -- Boundary 1 ------------------------------------------------------------------------------


def test_the_public_state_never_carries_a_hidden_status_or_an_unrevealed_clue() -> None:
    game, _ = engine()
    state = game.public_state()

    for info in state.cells:
        assert set(vars(info)) == {"id", "name", "profession"}

    revealed_cells = [card.cell for card in state.revealed]
    assert revealed_cells == ["A1"], "only face-up cards start in the knowledge base"
    for card in state.revealed:
        assert isinstance(card, RevealedCard)
        assert card.clue.id == card.cell


def test_the_engine_repr_does_not_leak_the_solution() -> None:
    game, _ = engine()

    assert "criminal" not in repr(game)
    assert "innocent" not in repr(game)
