"""Witness puzzle for the compound-clue extension (issue #41)."""

from __future__ import annotations

from pathlib import Path

from griductive.core.contracts import EncodedKB, PublicState
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.compound import encode_compound
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve as dpll_solve
from griductive.logic.uniqueness import uniqueness_check
from griductive.logic.varmap import build_var_map


def _encode(state: PublicState) -> EncodedKB:
    var_map = build_var_map(state.cells)
    clauses = []
    for card in state.revealed:
        clue = card.clue
        if clue.kind in ("fact", "same", "different"):
            raw = encode_binary_clue(clue, var_map)
        elif clue.kind == "compound":
            raw = encode_compound(clue, var_map)
        else:
            raw = encode_counting_clue(clue, var_map)
        clauses.extend(tuple(c) for c in raw)
    for cell, status in state.proved:
        var = var_map.primary[cell]
        clauses.append((var,) if status == "criminal" else (-var,))
    return EncodedKB(
        var_map=var_map,
        clauses=tuple(clauses),
        primary_vars=len(var_map.primary),
        aux_vars=var_map.total_vars - len(var_map.primary),
        clause_count=len(clauses),
    )


def _solve_sat(clauses, n_vars, assumptions=None):
    return dpll_solve(clauses, n_vars, assumptions=assumptions or ())


def test_compound_witness_forces_the_guard_first_and_is_unique():
    path = Path(__file__).resolve().parent / "fixtures" / "witness_compound.json"
    puzzle = load_puzzle(path)
    assert puzzle.id == "witness_compound"

    class Oracle:
        def entails(self, state, cell, status):
            kb = _encode(state)
            var = kb.var_map.primary[cell]
            assumption = (-var,) if status == "criminal" else (var,)
            result = dpll_solve(kb.clauses, kb.var_map.total_vars, assumptions=assumption)
            return result.status == "UNSAT"

    engine = GameEngine(puzzle, Oracle())
    agent = LogicAgent(_encode, _solve_sat)

    assert agent.solve(engine) == "solved"
    assert agent.trace[0].verdict == ("A1", "criminal")
    assert agent.trace[-1].step == 8

    full_state = engine.public_state()
    face_up_set = set(puzzle.face_up)
    full_kb = _encode(
        PublicState(
            n=full_state.n,
            cells=full_state.cells,
            revealed=full_state.revealed,
            proved=tuple(
                (card.cell, card.status)
                for card in full_state.revealed
                if card.cell in face_up_set
            ),
            unsolved=(),
        )
    )
    assert uniqueness_check(full_kb, solve=lambda clauses, n_vars: dpll_solve(clauses, n_vars)) == (
        "UNIQUE"
    )
