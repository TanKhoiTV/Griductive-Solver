"""Unit tests for the four controls: Load, Restart, Hint and Auto Solve (§4.1, Issue #50, B4)."""

from __future__ import annotations

import os
from dataclasses import dataclass

import pygame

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
from griductive.gui.controls import ControlsBar

# Ensure headless video driver
os.environ["SDL_VIDEODRIVER"] = "dummy"


def make_initial_3x3_state() -> PublicState:
    """Creates a controlled initial 3x3 PublicState with exactly 1 revealed card."""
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
    revealed = (
        RevealedCard(
            "A1",
            "innocent",
            Clue(id="A1", kind="same", region_cells=("A1", "B2")),
        ),
    )
    return PublicState(
        n=3,
        cells=cells,
        revealed=revealed,
        proved=(("A1", "innocent"),),
        unsolved=("B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
    )


class MockEngine:
    """Mock GameEngine supporting verdicts, restart, and state retrieval."""

    def __init__(self, initial_state: PublicState) -> None:
        self.initial_state = initial_state
        self.state = initial_state

    def public_state(self) -> PublicState:
        return self.state

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        if cell == "B2" and status == "innocent":
            clue = Clue(id="B2", kind="fact", region_cells=("C2",), status="criminal")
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
        return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

    def restart(self) -> None:
        self.state = self.initial_state


@dataclass
class MockHintResult:
    """Mock hint response following ADR-007 schema."""

    outcome: str
    cell: Cell | None = None
    status: Status | None = None


class MockLogicAgent:
    """Mock Deductive Logic Agent providing hint and step-by-step solve APIs."""

    def __init__(
        self,
        hint_cell: Cell | None = "B2",
        hint_status: Status | None = "innocent",
    ) -> None:
        self.hint_cell = hint_cell
        self.hint_status = hint_status
        self.hint_calls = 0
        self.solve_calls = 0

    def hint(self, state: PublicState) -> MockHintResult:
        self.hint_calls += 1
        if self.hint_cell is not None:
            return MockHintResult(
                outcome="FORCED",
                cell=self.hint_cell,
                status=self.hint_status,
            )
        return MockHintResult(outcome="UNKNOWN")

    def step(self, state: PublicState) -> tuple[DeductionStep, PublicState] | None:
        if len(state.unsolved) == 0:
            return None
        next_cell = state.unsolved[0]
        clue = Clue(id=next_cell, kind="fact", region_cells=(next_cell,), status="innocent")
        new_proved = tuple(list(state.proved) + [(next_cell, "innocent")])
        new_revealed = tuple(
            list(state.revealed) + [RevealedCard(cell=next_cell, status="innocent", clue=clue)]
        )
        new_unsolved = tuple(c for c in state.unsolved if c != next_cell)
        new_state = PublicState(
            n=state.n,
            cells=state.cells,
            revealed=new_revealed,
            proved=new_proved,
            unsolved=new_unsolved,
        )
        step = DeductionStep(
            step=1,
            active_clue_ids=("A1",),
            sat_queries=(),
            verdict=(next_cell, "innocent"),
            newly_revealed_clue=clue,
            kb_counts=KbCounts(9, 0, 10),
        )
        return step, new_state


def test_four_controls_present_and_hit_testing():
    """All 4 controls (Load, Restart, Hint, Auto Solve) are present and clickable (§4.1)."""
    bar = ControlsBar(pygame.Rect(0, 0, 1100, 70))

    # Button collision detection
    assert bar.handle_click(bar.btn_load_rect.center) == "load"
    assert bar.handle_click(bar.btn_restart_rect.center) == "restart"
    assert bar.handle_click(bar.btn_hint_rect.center) == "hint"
    assert bar.handle_click(bar.btn_autosolve_rect.center) == "auto_solve"

    # Click outside buttons
    assert bar.handle_click((10, 10)) is None

    # Keyboard shortcuts
    assert bar.handle_key(pygame.K_l) == "load"
    assert bar.handle_key(pygame.K_r) == "restart"
    assert bar.handle_key(pygame.K_h) == "hint"
    assert bar.handle_key(pygame.K_a) == "auto_solve"
    assert bar.handle_key(pygame.K_SPACE) == "auto_solve"
    assert bar.handle_key(pygame.K_z) is None


def test_restart_returns_to_initial_state_no_trace():
    """Restart returns board to initial revealed cards with no trace of previous run (§4.1)."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    app = GriductiveApp(engine=engine)

    assert len(app.state.proved) == 1
    assert len(app.state.revealed) == 1

    # Prove a card (B2)
    app.submit_verdict("B2", "innocent")
    assert len(app.state.proved) == 2
    assert len(app.state.revealed) == 2
    app.select_cell("B2")
    assert app.selected_cell == "B2"
    assert app.verdict_panel.last_feedback is not None

    # Call Restart
    app.restart()

    # Board must return to initial cards only
    assert len(app.state.proved) == 1
    assert len(app.state.revealed) == 1
    assert "B2" in app.state.unsolved
    assert "B2" not in dict(app.state.proved)

    # UI state must be completely cleared with no trace
    assert app.selected_cell is None
    assert len(app.highlight_cells) == 0
    assert app.verdict_panel.last_feedback is None
    assert not app.board_renderer.is_card_flipping("B2")
    assert "restarted" in app.hint_message.lower()


def test_hint_surfaces_forced_character():
    """Hint surfaces a forced character and highlights it on screen (§4.1, §4.4)."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    agent = MockLogicAgent(hint_cell="B2", hint_status="innocent")
    app = GriductiveApp(engine=engine, agent=agent)

    # Request hint
    res = app.request_hint()

    assert res is not None
    assert agent.hint_calls == 1

    # Surfaces forced cell and selects it
    assert app.selected_cell == "B2"
    assert "B2" in app.highlight_cells
    assert "B2" in app.hint_message
    assert "INNOCENT" in app.hint_message


def test_hint_deduction_stalled_unknown():
    """Hint gracefully handles stalled state with no forced moves (§4.1, ADR-007)."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    agent = MockLogicAgent(hint_cell=None)
    app = GriductiveApp(engine=engine, agent=agent)

    res = app.request_hint()
    assert res is not None
    assert "stalled" in app.hint_message.lower()


def test_auto_solve_step_progress():
    """Auto Solve reports step-by-step progress without blocking (B4, ADR-009)."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    agent = MockLogicAgent()
    app = GriductiveApp(engine=engine, agent=agent)

    unsolved_before = len(app.state.unsolved)

    # Execute one step
    progressed = app.step_auto_solve()
    assert progressed is True

    # One card solved and flipped
    assert len(app.state.unsolved) == unsolved_before - 1
    assert "step 1" in app.hint_message.lower()

    # Renders cleanly during solve
    app.render_frame()


def test_load_puzzle_resets_and_initialises():
    """Load puzzle replaces the public state and re-arms initial baseline (§4.1)."""
    initial_state = make_initial_3x3_state()
    app = GriductiveApp(state=initial_state)

    # Create new 2x2 state
    new_cells = (
        CellInfo("A1", "Alice", "Doctor"),
        CellInfo("B1", "Bob", "Judge"),
        CellInfo("A2", "Charlie", "Clerk"),
        CellInfo("B2", "David", "Guard"),
    )
    new_state = PublicState(
        n=2,
        cells=new_cells,
        revealed=(),
        proved=(),
        unsolved=("A1", "B1", "A2", "B2"),
    )

    app.load_puzzle(new_state)

    assert app.state.n == 2
    assert len(app.state.cells) == 4
    assert len(app.state.proved) == 0
    assert app.selected_cell is None
    assert len(app.highlight_cells) == 0


def test_gui_boundary_b4_no_cnf_or_dpll():
    """Boundary 4: Controls module must never import CNF encoder or DPLL solver."""
    import sys

    import griductive.gui.controls  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
