"""Hint uses public clues and the same deterministic entailment path as deduction."""

from dataclasses import asdict

import pytest

from griductive.core.contracts import CellInfo, Clue, EncodedKB, PublicState, RevealedCard
from griductive.logic.agent import HintResult, LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve
from griductive.logic.varmap import build_var_map

CELLS = (
    CellInfo("A1", "Zoe", ""), CellInfo("B1", "Mike", ""),
    CellInfo("A2", "Amy", ""), CellInfo("B2", "Ken", ""),
)


def encode_public(state):
    """Compose the production encoders using only this public snapshot."""
    variables = build_var_map(state.cells)
    clauses = []
    for card in state.revealed:
        encoder = (
            encode_binary_clue if card.clue.kind in {"fact", "same", "different"}
            else encode_counting_clue
        )
        clauses.extend(encoder(card.clue, variables))
    clauses.extend(
        [variables.primary[cell] if status == "criminal" else -variables.primary[cell]]
        for cell, status in state.proved
    )
    return EncodedKB(
        variables, tuple(map(tuple, clauses)), len(CELLS), 0, len(clauses)
    )


def state_with(clue, *, unsolved=("B2", "A2", "B1")):
    return PublicState(
        2, CELLS, (RevealedCard("A1", "innocent", clue),),
        (("A1", "innocent"),), unsolved,
    )


@pytest.mark.parametrize("status", ["criminal", "innocent"])
def test_hint_names_a_proved_character_without_changing_the_snapshot(status):
    state = state_with(Clue("A1", "fact", ("B1",), status=status))
    before = asdict(state)
    agent = LogicAgent(encode_public, solve)

    assert agent.hint(state) == HintResult("FORCED", "B1", status)
    assert agent.next_forced(state) == ("B1", status)
    assert asdict(state) == before


def test_hint_uses_entailment_for_combined_public_knowledge_and_row_order():
    # A1 is innocent; exactly two of these three makes both B1 and A2 criminal.
    state = state_with(Clue("A1", "exactly", ("A1", "B1", "A2"), k=2))
    assert build_var_map(CELLS).primary["A2"] < build_var_map(CELLS).primary["B1"]
    assert LogicAgent(encode_public, solve).hint(state) == HintResult("FORCED", "B1", "criminal")


@pytest.mark.parametrize(
    ("clue", "unsolved", "outcome"),
    [
        (Clue("A1", "fact", ("A1",), status="innocent"), ("B1",), "UNKNOWN"),
        (Clue("A1", "fact", ("A1",), status="innocent"), (), "SOLVED"),
        (Clue("A1", "fact", ("A1",), status="criminal"), ("B1",), "INCONSISTENT"),
        (Clue("A1", "fact", ("A1",), status="criminal"), (), "INCONSISTENT"),
    ],
)
def test_non_forced_hints_are_explicit_and_never_guess(clue, unsolved, outcome):
    result = LogicAgent(encode_public, solve).hint(state_with(clue, unsolved=unsolved))
    assert result == HintResult(outcome)


def test_hint_boundary_accepts_only_public_fields_and_does_not_cache_a_hint():
    class PublicFieldsOnly:
        """Fail immediately if any dependency asks for more than Boundary 1 permits."""

        def __init__(self, snapshot):
            self.__dict__.update(asdict(snapshot))
            # Preserve the typed public records rather than the asdict representations.
            self.cells = snapshot.cells
            self.revealed = snapshot.revealed
            self.proved = snapshot.proved
            self.unsolved = snapshot.unsolved

        def __getattr__(self, name):
            pytest.fail(f"Hint attempted to read a non-public field: {name}")

    agent = LogicAgent(encode_public, solve)
    forced = state_with(Clue("A1", "fact", ("B1",), status="criminal"))
    stalled = state_with(Clue("A1", "fact", ("A1",), status="innocent"))
    assert agent.hint(PublicFieldsOnly(forced)) == HintResult("FORCED", "B1", "criminal")
    assert agent.hint(PublicFieldsOnly(stalled)) == HintResult("UNKNOWN")
    assert agent.hint(PublicFieldsOnly(forced)) == HintResult("FORCED", "B1", "criminal")
