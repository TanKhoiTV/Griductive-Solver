"""Validation tests for the benchmark puzzle set (Issue #26, Boundary 6)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from griductive.core.contracts import Cell, EncodedKB, PublicState, Status
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve as dpll_solve
from griductive.logic.uniqueness import uniqueness_check
from griductive.logic.varmap import build_var_map

ROOT = Path(__file__).resolve().parents[1]
PUZZLES_DIR = ROOT / "Source" / "griductive" / "core" / "puzzles"
CREDITS_PATH = ROOT / "CREDITS.md"

ALLOWED_TOP_LEVEL_KEYS = {"id", "name", "n", "face_up", "cells"}
ALLOWED_CELL_KEYS = {"id", "name", "profession", "status", "clue"}


def _encode_public_state(state: PublicState) -> EncodedKB:
    var_map = build_var_map(state.cells)
    clauses: list[tuple[int, ...]] = []
    for card in state.revealed:
        clue = card.clue
        if clue.kind in ("fact", "same", "different"):
            raw = encode_binary_clue(clue, var_map)
        else:
            raw = encode_counting_clue(clue, var_map)
        clauses.extend(tuple(c) for c in raw)
    for cell, status in state.proved:
        v = var_map.primary[cell]
        clauses.append((v,) if status == "criminal" else (-v,))
    return EncodedKB(
        var_map=var_map,
        clauses=tuple(clauses),
        primary_vars=len(var_map.primary),
        aux_vars=var_map.total_vars - len(var_map.primary),
        clause_count=len(clauses),
    )


class _CoreOracle:
    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        kb = _encode_public_state(state)
        v = kb.var_map.primary[cell]
        asm = (-v,) if status == "criminal" else (v,)
        return dpll_solve(kb.clauses, kb.var_map.total_vars, assumptions=asm).status == "UNSAT"


def _puzzle_files() -> list[Path]:
    return sorted(PUZZLES_DIR.glob("*.json"))


def test_benchmark_set_covers_required_grid_sizes() -> None:
    """§4.5 requires several 3x3 and 4x4 puzzles, plus an optional 5x5 stress case."""
    sizes: dict[int, int] = {}
    for path in _puzzle_files():
        puzzle = load_puzzle(path)
        sizes[puzzle.n] = sizes.get(puzzle.n, 0) + 1
    assert sizes.get(3, 0) >= 3
    assert sizes.get(4, 0) >= 3
    assert sizes.get(5, 0) >= 1


@pytest.mark.parametrize("path", _puzzle_files(), ids=lambda p: p.stem)
def test_puzzle_has_no_derived_or_cached_fields(path: Path) -> None:
    """Boundary 6: puzzle JSON carries only frozen schema fields."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert set(raw.keys()) == ALLOWED_TOP_LEVEL_KEYS
    for cell in raw["cells"]:
        assert set(cell.keys()) == ALLOWED_CELL_KEYS


@pytest.mark.parametrize("path", _puzzle_files(), ids=lambda p: p.stem)
def test_puzzle_is_credited_in_credits_md(path: Path) -> None:
    """CREDITS.md policy: every committed puzzle has a provenance row."""
    puzzle = load_puzzle(path)
    credits_text = CREDITS_PATH.read_text(encoding="utf-8")
    assert f"`{puzzle.id}`" in credits_text


@pytest.mark.parametrize("path", _puzzle_files(), ids=lambda p: p.stem)
def test_puzzle_solves_without_guessing_and_is_unique(path: Path) -> None:
    """Every committed puzzle loads, is solved by LogicAgent, and has a unique model (§2.2)."""
    puzzle = load_puzzle(path)
    engine = GameEngine(puzzle, _CoreOracle())
    agent = LogicAgent(
        _encode_public_state,
        lambda clauses, n_vars, assumptions: dpll_solve(
            clauses, n_vars, assumptions=assumptions
        ),
    )

    outcome = agent.solve(engine)
    assert outcome == "solved"

    full_state = engine.public_state()
    face_up_set = set(puzzle.face_up)
    full_kb = _encode_public_state(
        PublicState(
            n=full_state.n,
            cells=full_state.cells,
            revealed=full_state.revealed,
            proved=tuple((c.cell, c.status) for c in full_state.revealed if c.cell in face_up_set),
            unsolved=(),
        )
    )
    assert uniqueness_check(full_kb, solve=lambda c, nv: dpll_solve(c, nv)) == "UNIQUE"
