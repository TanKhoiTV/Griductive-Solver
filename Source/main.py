"""Entry point for the Griductive solver (§4.1, §5).

Wires the Pygame GUI (:class:`griductive.gui.app.GriductiveApp`) directly to the official
core loader (:func:`griductive.core.loader.load_puzzle`), game engine
(:class:`griductive.core.engine.GameEngine`), deductive agent
(:class:`griductive.logic.agent.LogicAgent`), CNF encoder
(:func:`griductive.bench.harness.default_encode_kb`), and DPLL SAT solver
(:func:`griductive.logic.dpll.solve`).
"""

from __future__ import annotations

import json
from pathlib import Path

from griductive.bench.harness import default_encode_kb
from griductive.core.contracts import Cell, PublicState, SATResult, Status
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.gui.app import GriductiveApp
from griductive.gui.overlays import PuzzleOption
from griductive.logic.agent import LogicAgent
from griductive.logic.dpll import solve as dpll_solve

PUZZLES_DIR: Path = Path(__file__).resolve().parent / "griductive" / "core" / "puzzles"
CAMPAIGN_PUZZLES_DIR: Path = PUZZLES_DIR / "campaign"


class DpllEntailmentOracle:
    """Entailment oracle backed by the official CNF encoder and DPLL solver (Boundary 2)."""

    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        """Return whether ``state`` entails ``status`` for ``cell``."""
        kb = default_encode_kb(state)
        variable = kb.var_map.primary[cell]
        assumptions = (-variable,) if status == "criminal" else (variable,)
        return (
            dpll_solve(kb.clauses, kb.var_map.total_vars, assumptions=assumptions).status
            == "UNSAT"
        )


def _solve_sat(
    clauses: tuple[tuple[int, ...], ...],
    num_vars: int,
    assumptions: tuple[int, ...],
) -> SATResult:
    """Adapter matching ``LogicAgent``'s ``SatSolve`` signature using ``dpll.solve``."""
    return dpll_solve(clauses, num_vars, assumptions=assumptions)


def discover_puzzle_files(puzzles_dir: Path | None = None) -> list[Path]:
    """Finds GUI campaign puzzle JSON files under ``Source/griductive/core/puzzles/campaign/``."""
    target_dir = puzzles_dir if puzzles_dir is not None else CAMPAIGN_PUZZLES_DIR
    if not target_dir.is_dir():
        return []
    return sorted(
        path
        for path in target_dir.iterdir()
        if path.is_file() and path.suffix.lower() == ".json"
    )


def build_runtime(
    puzzles_dir: Path | None = None,
) -> tuple[PublicState, GameEngine, LogicAgent, list[PuzzleOption]]:
    """Builds the active runtime wired to ``GameEngine``, ``LogicAgent``, and DPLL."""
    puzzle_files = discover_puzzle_files(puzzles_dir)
    if not puzzle_files:
        raise FileNotFoundError(
            f"No puzzle JSON files found in {puzzles_dir or CAMPAIGN_PUZZLES_DIR}."
        )

    options: list[PuzzleOption] = []
    for path in puzzle_files:
        meta = json.loads(path.read_text(encoding="utf-8"))
        size = int(meta["n"])
        options.append(
            PuzzleOption(
                puzzle_id=str(meta["id"]),
                title=str(meta["name"]),
                size=size,
                source=path,
                subtitle=f"ARCHIVE // {size * size} CELLS",
            )
        )

    initial_puzzle = load_puzzle(puzzle_files[0])
    engine = GameEngine(initial_puzzle, DpllEntailmentOracle())
    agent = LogicAgent(default_encode_kb, _solve_sat)
    return engine.public_state(), engine, agent, options


def main(step_delay_s: float = 0.3) -> int:
    """Entry point for the Griductive solver."""
    initial_state, engine, agent, options = build_runtime()
    app = GriductiveApp(
        state=initial_state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id if options else None,
        show_start_menu=True,
        step_delay_s=step_delay_s,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
