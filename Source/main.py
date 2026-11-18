"""Entry point for the Griductive solver (§4.1, §5).

Launches the playable Pygame GUI application connected to the official game engine
(Role A) and logic agent (Role E) when available on ``main``, with a multi-puzzle
playable fallback runtime (3x3 and 4x4 deduction chains) adhering strictly to Boundary 4.
"""

from __future__ import annotations

import importlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from griductive.core.contracts import (
    Cell,
    CellInfo,
    Clue,
    DeductionStep,
    KbCounts,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.gui.app import GriductiveApp
from griductive.gui.overlays import PuzzleOption


@dataclass(frozen=True)
class DemoPuzzleSpec:
    """Self-contained playable puzzle bundle for the built-in multi-puzzle catalog."""

    puzzle_id: str
    title: str
    subtitle: str
    initial_state: PublicState
    hidden_statuses: dict[Cell, Status]
    hidden_clues: dict[Cell, Clue]
    deduction_order: tuple[Cell, ...]
    prerequisites: dict[Cell, tuple[Cell, ...]]


def build_demo_puzzle() -> tuple[PublicState, dict[Cell, Status], dict[Cell, Clue]]:
    """Builds a playable 3x3 deduction puzzle with a full logical deduction chain."""
    cells = (
        CellInfo("A1", "Alice", "Doctor"),
        CellInfo("B1", "Bob", "Judge"),
        CellInfo("C1", "Charlie", "Merchant"),
        CellInfo("A2", "David", "Blacksmith"),
        CellInfo("B2", "Emma", "Scholar"),
        CellInfo("C2", "Frank", "Guard"),
        CellInfo("A3", "Grace", "Farmer"),
        CellInfo("B3", "Henry", "Baker"),
        CellInfo("C3", "Ivy", "Innkeeper"),
    )

    hidden_statuses: dict[Cell, Status] = {
        "A1": "innocent",
        "B2": "innocent",
        "A2": "innocent",
        "C2": "criminal",
        "C3": "criminal",
        "B1": "criminal",
        "B3": "innocent",
        "A3": "innocent",
        "C1": "innocent",
    }

    hidden_clues: dict[Cell, Clue] = {
        "A1": Clue(id="A1", kind="same", region_cells=("A1", "B2")),
        "B2": Clue(id="B2", kind="different", region_cells=("A2", "C2")),
        "A2": Clue(id="A2", kind="fact", region_cells=("C2",), status="criminal"),
        "C2": Clue(id="C2", kind="fact", region_cells=("C3",), status="criminal"),
        "C3": Clue(id="C3", kind="same", region_cells=("B1", "C3")),
        "B1": Clue(id="B1", kind="fact", region_cells=("B3",), status="innocent"),
        "B3": Clue(id="B3", kind="same", region_cells=("A3", "B3")),
        "A3": Clue(id="A3", kind="same", region_cells=("C1", "A3")),
        "C1": Clue(id="C1", kind="fact", region_cells=("A1",), status="innocent"),
    }

    initial_revealed = (
        RevealedCard(cell="A1", status="innocent", clue=hidden_clues["A1"]),
    )
    initial_state = PublicState(
        n=3,
        cells=cells,
        revealed=initial_revealed,
        proved=(("A1", "innocent"),),
        unsolved=("B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
    )

    return initial_state, hidden_statuses, hidden_clues


def build_demo_3x3_spec() -> DemoPuzzleSpec:
    """Returns the built-in 3x3 deduction puzzle packaged as a ``DemoPuzzleSpec``."""
    initial_state, statuses, clues = build_demo_puzzle()
    order: tuple[Cell, ...] = ("B2", "A2", "C2", "C3", "B1", "B3", "A3", "C1")
    prereqs: dict[Cell, tuple[Cell, ...]] = {
        "B2": ("A1",),
        "A2": ("B2",),
        "C2": ("A2",),
        "C3": ("C2",),
        "B1": ("C3",),
        "B3": ("B1",),
        "A3": ("B3",),
        "C1": ("A3",),
    }
    return DemoPuzzleSpec(
        puzzle_id="demo_3x3",
        title="SECTOR 01 // 3x3 CHAIN",
        subtitle="BUILT-IN // 9 CELLS",
        initial_state=initial_state,
        hidden_statuses=statuses,
        hidden_clues=clues,
        deduction_order=order,
        prerequisites=prereqs,
    )


def build_demo_4x4_spec() -> DemoPuzzleSpec:
    """Builds a logically sound 4x4 puzzle showcasing all 6 core clue templates."""
    cells = (
        CellInfo("A1", "Alice", "Doctor"),
        CellInfo("B1", "Bob", "Judge"),
        CellInfo("C1", "Charlie", "Merchant"),
        CellInfo("D1", "Diana", "Architect"),
        CellInfo("A2", "Edward", "Blacksmith"),
        CellInfo("B2", "Fiona", "Scholar"),
        CellInfo("C2", "George", "Guard"),
        CellInfo("D2", "Hannah", "Chemist"),
        CellInfo("A3", "Isaac", "Farmer"),
        CellInfo("B3", "Julia", "Baker"),
        CellInfo("C3", "Kevin", "Courier"),
        CellInfo("D3", "Laura", "Pilot"),
        CellInfo("A4", "Marcus", "Mason"),
        CellInfo("B4", "Nora", "Analyst"),
        CellInfo("C4", "Owen", "Tailor"),
        CellInfo("D4", "Paula", "Warden"),
    )

    hidden_statuses: dict[Cell, Status] = {
        "A1": "innocent",
        "B1": "criminal",
        "C1": "innocent",
        "D1": "criminal",
        "A2": "innocent",
        "B2": "innocent",
        "C2": "criminal",
        "D2": "innocent",
        "A3": "criminal",
        "B3": "innocent",
        "C3": "innocent",
        "D3": "criminal",
        "A4": "innocent",
        "B4": "criminal",
        "C4": "criminal",
        "D4": "innocent",
    }

    hidden_clues: dict[Cell, Clue] = {
        "A1": Clue(id="A1", kind="same", region_cells=("A1", "B2")),
        "B2": Clue(id="B2", kind="different", region_cells=("B2", "B1")),
        "B1": Clue(id="B1", kind="fact", region_cells=("C1",), status="innocent"),
        "C1": Clue(id="C1", kind="exactly", region_cells=("A1", "B1", "C1", "D1"), k=2),
        "D1": Clue(id="D1", kind="different", region_cells=("D1", "D2")),
        "D2": Clue(id="D2", kind="at_most", region_cells=("A2", "B2"), k=0),
        "A2": Clue(id="A2", kind="at_least", region_cells=("A2", "B2", "C2", "D2"), k=1),
        "C2": Clue(id="C2", kind="same", region_cells=("C2", "A3")),
        "A3": Clue(id="A3", kind="different", region_cells=("A3", "B3")),
        "B3": Clue(id="B3", kind="same", region_cells=("B3", "C3")),
        "C3": Clue(id="C3", kind="exactly", region_cells=("A3", "B3", "C3", "D3"), k=2),
        "D3": Clue(id="D3", kind="different", region_cells=("D3", "A4")),
        "A4": Clue(id="A4", kind="fact", region_cells=("B4",), status="criminal"),
        "B4": Clue(id="B4", kind="same", region_cells=("B4", "C4")),
        "C4": Clue(id="C4", kind="exactly", region_cells=("A4", "B4", "C4", "D4"), k=2),
        "D4": Clue(id="D4", kind="fact", region_cells=("A1",), status="innocent"),
    }

    order: tuple[Cell, ...] = (
        "B2",
        "B1",
        "C1",
        "D1",
        "D2",
        "A2",
        "C2",
        "A3",
        "B3",
        "C3",
        "D3",
        "A4",
        "B4",
        "C4",
        "D4",
    )
    prereqs: dict[Cell, tuple[Cell, ...]] = {
        "B2": ("A1",),
        "B1": ("B2",),
        "C1": ("B1",),
        "D1": ("A1", "B1", "C1"),
        "D2": ("D1",),
        "A2": ("D2",),
        "C2": ("A2", "B2", "D2"),
        "A3": ("C2",),
        "B3": ("A3",),
        "C3": ("B3",),
        "D3": ("A3", "B3", "C3"),
        "A4": ("D3",),
        "B4": ("A4",),
        "C4": ("B4",),
        "D4": ("A4", "B4", "C4"),
    }

    unsolved = tuple(info.id for info in cells if info.id != "A1")
    initial_state = PublicState(
        n=4,
        cells=cells,
        revealed=(RevealedCard(cell="A1", status="innocent", clue=hidden_clues["A1"]),),
        proved=(("A1", "innocent"),),
        unsolved=unsolved,
    )
    return DemoPuzzleSpec(
        puzzle_id="demo_4x4",
        title="SECTOR 02 // 4x4 FULL GRAMMAR",
        subtitle="BUILT-IN // 16 CELLS",
        initial_state=initial_state,
        hidden_statuses=hidden_statuses,
        hidden_clues=hidden_clues,
        deduction_order=order,
        prerequisites=prereqs,
    )


class DemoEngine:
    """Interactive game engine managing puzzle transitions and single reveal path (§4.1, B4)."""

    def __init__(
        self,
        initial_state: PublicState,
        statuses: dict[Cell, Status],
        clues: dict[Cell, Clue],
        deduction_order: tuple[Cell, ...] | None = None,
        prerequisites: dict[Cell, tuple[Cell, ...]] | None = None,
    ) -> None:
        self.initial_state = initial_state
        self.state = initial_state
        self.hidden_statuses = dict(statuses)
        self.hidden_clues = dict(clues)

        default_3x3 = build_demo_3x3_spec()
        if deduction_order is not None:
            self.deduction_order: tuple[Cell, ...] = tuple(deduction_order)
        elif initial_state.n == 3 and set(statuses.keys()) == set(
            default_3x3.hidden_statuses.keys()
        ):
            self.deduction_order = default_3x3.deduction_order
        else:
            self.deduction_order = tuple(initial_state.unsolved)

        if prerequisites is not None:
            self.prerequisites: dict[Cell, tuple[Cell, ...]] = dict(prerequisites)
        elif initial_state.n == 3 and set(statuses.keys()) == set(
            default_3x3.hidden_statuses.keys()
        ):
            self.prerequisites = dict(default_3x3.prerequisites)
        else:
            self.prerequisites = {}

    @classmethod
    def from_spec(cls, spec: DemoPuzzleSpec) -> DemoEngine:
        """Constructs a ``DemoEngine`` directly from a ``DemoPuzzleSpec``."""
        return cls(
            initial_state=spec.initial_state,
            statuses=spec.hidden_statuses,
            clues=spec.hidden_clues,
            deduction_order=spec.deduction_order,
            prerequisites=spec.prerequisites,
        )

    def public_state(self) -> PublicState:
        return self.state

    def restart(self) -> None:
        """Restores the board to initial revealed cards without traces of previous runs."""
        self.state = self.initial_state

    def load_puzzle(self, puzzle: Any) -> None:
        """Loads a ``DemoPuzzleSpec`` or ``PublicState`` into the engine."""
        if isinstance(puzzle, DemoPuzzleSpec):
            self.initial_state = puzzle.initial_state
            self.state = puzzle.initial_state
            self.hidden_statuses = dict(puzzle.hidden_statuses)
            self.hidden_clues = dict(puzzle.hidden_clues)
            self.deduction_order = tuple(puzzle.deduction_order)
            self.prerequisites = dict(puzzle.prerequisites)
        elif isinstance(puzzle, PublicState):
            self.initial_state = puzzle
            self.state = puzzle

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        """Validates verdict and performs single atomic reveal on acceptance (ADR-009)."""
        if cell not in self.state.unsolved:
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)

        true_status = self.hidden_statuses.get(cell)
        revealed_cells = {rc.cell for rc in self.state.revealed}
        required = self.prerequisites.get(cell, ())
        is_forced_now = bool(required) and all(req in revealed_cells for req in required)

        # If the cell is logically forced by current clues, opposite call is CONTRADICTED
        if is_forced_now:
            if status != true_status:
                return VerdictResult(cell=cell, verdict="CONTRADICTED")
        else:
            # Not forced yet: speculative guess is NOT_PROVABLE (never leaks hidden truth)
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

        # Acceptance: atomically record proved status and reveal card (single reveal path)
        clue = self.hidden_clues[cell]
        new_proved = tuple(list(self.state.proved) + [(cell, status)])
        new_revealed = tuple(
            list(self.state.revealed) + [RevealedCard(cell=cell, status=status, clue=clue)]
        )
        new_unsolved = tuple(c for c in self.state.unsolved if c != cell)

        self.state = PublicState(
            n=self.state.n,
            cells=self.state.cells,
            revealed=new_revealed,
            proved=new_proved,
            unsolved=new_unsolved,
        )
        return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)


class DemoAgent:
    """Interactive logic agent providing hint and non-blocking solve stepping (§4.4, B4)."""

    def __init__(self, engine: DemoEngine, step_delay_s: float = 0.3) -> None:
        self.engine = engine
        self.step_delay_s = max(0.0, float(step_delay_s))

    def hint(self, state: PublicState) -> tuple[Cell, Status] | None:
        """Returns the first forced move in the active puzzle's deduction order (ADR-007)."""
        revealed_cells = {rc.cell for rc in state.revealed}
        for cell in self.engine.deduction_order:
            if cell in state.unsolved:
                required = self.engine.prerequisites.get(cell, ())
                if not required or all(req in revealed_cells for req in required):
                    status = self.engine.hidden_statuses[cell]
                    return (cell, status)
        return None

    def step(self, state: PublicState) -> tuple[DeductionStep, PublicState] | None:
        """Executes one step of deduction (ADR-009)."""
        next_hint = self.hint(state)
        if next_hint is None:
            return None

        cell, status = next_hint
        result = self.engine.submit_verdict(cell, status)
        if result.verdict != "ACCEPTED":
            return None

        clue = self.engine.hidden_clues.get(cell)
        new_state = self.engine.public_state()
        total_vars = new_state.n * new_state.n
        step = DeductionStep(
            step=len(new_state.proved),
            active_clue_ids=tuple(rc.clue.id for rc in new_state.revealed),
            sat_queries=(),
            verdict=(cell, status),
            newly_revealed_clue=clue,
            kb_counts=KbCounts(
                primary_vars=total_vars,
                aux_vars=0,
                clause_count=len(new_state.revealed) * 2,
            ),
        )
        return step, new_state

    def solve(self, state: PublicState, on_step: Any = None) -> None:
        """Runs the deduction loop emitting per-step callbacks (ADR-009)."""
        current_state = state
        while len(current_state.unsolved) > 0:
            step_result = self.step(current_state)
            if step_result is None:
                break
            step, current_state = step_result
            if on_step is not None:
                on_step(step, current_state)
            if self.step_delay_s > 0.0:
                time.sleep(self.step_delay_s)


def _discover_core_puzzle_files() -> list[Path]:
    """Finds file-based puzzle definitions under ``Source/griductive/core/puzzles/``."""
    puzzles_dir = Path(__file__).resolve().parent / "griductive" / "core" / "puzzles"
    if not puzzles_dir.is_dir():
        return []
    supported = {".json", ".yaml", ".yml", ".toml"}
    return sorted(
        path
        for path in puzzles_dir.iterdir()
        if path.is_file() and path.suffix.lower() in supported
    )


def _try_build_production_runtime() -> tuple[Any, Any, list[PuzzleOption]] | None:
    """Attempts to wire official Role A ``GameEngine`` and Role E ``LogicAgent`` if merged."""
    try:
        engine_mod = importlib.import_module("griductive.core.engine")
        agent_mod = importlib.import_module("griductive.logic.agent")
    except ImportError:
        return None

    engine_cls = getattr(engine_mod, "GameEngine", None)
    agent_cls = getattr(agent_mod, "LogicAgent", None)
    puzzle_files = _discover_core_puzzle_files()
    if engine_cls is None or agent_cls is None or not puzzle_files:
        return None

    try:
        loader_mod = importlib.import_module("griductive.core.loader")
        load_fn = getattr(loader_mod, "load_puzzle", None)
    except ImportError:
        load_fn = None

    options: list[PuzzleOption] = []
    for path in puzzle_files:
        board_size = 4 if "4x4" in path.stem else (5 if "5x5" in path.stem else 3)
        source: Any = load_fn(path) if callable(load_fn) else path
        options.append(
            PuzzleOption(
                puzzle_id=path.stem,
                title=path.stem.replace("_", " ").upper(),
                size=board_size,
                source=source,
                subtitle=f"ARCHIVE // {path.suffix.lstrip('.').upper()}",
            )
        )

    try:
        engine = engine_cls(options[0].source)
        agent = agent_cls(engine)
    except Exception:
        return None
    return engine, agent, options


def build_runtime(
    step_delay_s: float = 0.3,
) -> tuple[PublicState, Any, Any, list[PuzzleOption]]:
    """Builds the active runtime (official Engine/Agent if present, else built-in catalog)."""
    production = _try_build_production_runtime()
    if production is not None:
        engine, agent, options = production
        return engine.public_state(), engine, agent, options

    specs = (build_demo_3x3_spec(), build_demo_4x4_spec())
    options = [
        PuzzleOption(
            puzzle_id=spec.puzzle_id,
            title=spec.title,
            size=spec.initial_state.n,
            source=spec,
            subtitle=spec.subtitle,
        )
        for spec in specs
    ]
    engine = DemoEngine.from_spec(specs[0])
    agent = DemoAgent(engine, step_delay_s=step_delay_s)
    return engine.public_state(), engine, agent, options


def main() -> int:
    """Entry point for the Griductive solver."""
    initial_state, engine, agent, options = build_runtime()
    app = GriductiveApp(
        state=initial_state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id if options else None,
        show_start_menu=True,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
