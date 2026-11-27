"""Unit tests for the four controls: Load, Restart, Hint and Auto Solve (§4.1, Issue #50, B4)."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass

import pygame
from _boundary import assert_gui_is_solver_free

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
from griductive.gui.app import (
    AUTO_SOLVE_DONE_EVENT,
    AUTO_SOLVE_STEP_EVENT,
    GriductiveApp,
)
from griductive.gui.controls import ControlsBar
from griductive.gui.theme import (
    BOTTOM_BAR_HEIGHT,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_FOOTER_BG,
    COLOR_HEADER_BG,
    COLOR_SURFACE,
    HEADER_HEIGHT,
    HEADER_TICKER_HEIGHT,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)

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


def test_controls_bar_render_states_and_ticker():
    """Renders 74px Graphic Realism header, hover inversions, active loader, and 22px ticker."""
    pygame.init()
    try:
        bar = ControlsBar(pygame.Rect(0, 0, WINDOW_WIDTH, HEADER_HEIGHT))
        assert bar.ticker_rect.height == HEADER_TICKER_HEIGHT
        assert bar.btn_autosolve_rect.bottom <= bar.ticker_rect.top

        surface = pygame.Surface((WINDOW_WIDTH, HEADER_HEIGHT))

        # 1. Idle state: hero AUTO SOLVE button has solid Acid Lime background
        bar.render(
            surface,
            mouse_pos=(0, 0),
            is_solving=False,
            status_message=None,
            board_meta="3x3 GRID // KB 01/09",
        )
        assert surface.get_at((2, 2))[:3] == COLOR_HEADER_BG
        assert surface.get_at((bar.btn_autosolve_rect.left + 4, bar.btn_autosolve_rect.top + 4))[
            :3
        ] == COLOR_ACCENT_LIME

        # 2. Hovered HINT button inverts to solid Electric Cyan
        bar.render(
            surface,
            mouse_pos=bar.btn_hint_rect.center,
            is_solving=False,
            status_message="HINT: Cell B2 is logically forced as INNOCENT!",
            board_meta="3x3 GRID // KB 01/09",
        )
        assert surface.get_at((bar.btn_hint_rect.left + 4, bar.btn_hint_rect.top + 4))[
            :3
        ] == COLOR_ACCENT_CYAN

        # 3. Active Auto Solve flips to obsidian fill with Acid Lime border & pixel loader
        bar.render(
            surface,
            mouse_pos=(0, 0),
            is_solving=True,
            status_message="Auto Solve running...",
            board_meta="3x3 GRID // KB 01/09",
            loader_phase=2,
        )
        assert surface.get_at((bar.btn_autosolve_rect.left + 4, bar.btn_autosolve_rect.top + 4))[
            :3
        ] == COLOR_SURFACE
    finally:
        pygame.quit()


def test_app_shell_frame_geometry_and_bottom_bar():
    """Workspace, board, and inspector fit cleanly between 74px header and 32px bottom bar."""
    initial_state = make_initial_3x3_state()
    app = GriductiveApp(state=initial_state)

    assert app.controls_bar.bounds == pygame.Rect(0, 0, WINDOW_WIDTH, HEADER_HEIGHT)
    assert app.bottom_bar_rect == pygame.Rect(
        0,
        WINDOW_HEIGHT - BOTTOM_BAR_HEIGHT,
        WINDOW_WIDTH,
        BOTTOM_BAR_HEIGHT,
    )
    assert app.board_renderer.bounds.top >= HEADER_HEIGHT
    assert app.board_renderer.bounds.bottom <= app.bottom_bar_rect.top
    assert app.side_panel_rect.top >= HEADER_HEIGHT
    assert app.side_panel_rect.bottom <= app.bottom_bar_rect.top
    assert app.verdict_panel.bounds.bottom <= app.side_panel_rect.bottom

    # Renders loaded and empty states cleanly
    app.render_frame()
    assert app.screen.get_at((2, app.bottom_bar_rect.bottom - 2))[:3] == COLOR_FOOTER_BG

    empty_app = GriductiveApp(state=None)
    empty_app.render_frame()


def test_auto_solve_supports_hint_and_engine_solve_contract():
    """GriductiveApp works directly with LogicAgent-style hint() and solve(engine, on_step=...)."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)

    class _HintAndSolveOnlyAgent:
        def __init__(self) -> None:
            self.solve_target = None

        def hint(self, state: PublicState) -> MockHintResult:
            if "B2" in state.unsolved:
                return MockHintResult(outcome="FORCED", cell="B2", status="innocent")
            return MockHintResult(outcome="UNKNOWN")

        def solve(self, solve_engine, *, on_step=None) -> str:
            self.solve_target = solve_engine
            res = solve_engine.submit_verdict("B2", "innocent")
            assert res.verdict == "ACCEPTED"
            new_state = solve_engine.public_state()
            step = DeductionStep(
                step=1,
                active_clue_ids=("A1",),
                sat_queries=(),
                verdict=("B2", "innocent"),
                newly_revealed_clue=res.revealed,
                kb_counts=KbCounts(9, 0, len(new_state.revealed)),
            )
            if on_step is not None:
                on_step(step, new_state)
            return "solved"

    agent = _HintAndSolveOnlyAgent()
    app = GriductiveApp(engine=engine, agent=agent, step_delay_s=0.0)

    # Single step works via agent.hint() + engine.submit_verdict() without requiring .step()
    assert app.step_auto_solve() is True
    assert "B2" not in app.state.unsolved

    # Async start_auto_solve dispatches steps via Pygame events without blocking
    app.restart()
    app.start_auto_solve()
    deadline = 100
    while app.is_auto_solving and deadline > 0:
        app.pump_auto_solve_events()
        pygame.time.wait(5)
        deadline -= 1
    assert getattr(agent.solve_target, "_engine", agent.solve_target) is engine
    assert not app.is_auto_solving
    assert "B2" not in app.state.unsolved


def test_auto_solve_dispatches_via_pygame_events_on_ui_thread():
    """Worker posts AUTO_SOLVE_STEP/DONE events; UI state updates only when consumed."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    worker_thread_ids: list[int] = []
    main_thread_id = threading.get_ident()

    class _EventCheckingAgent:
        def solve(self, solve_engine, *, on_step=None) -> str:
            worker_thread_ids.append(threading.get_ident())
            res = solve_engine.submit_verdict("B2", "innocent")
            assert res.verdict == "ACCEPTED"
            new_state = solve_engine.public_state()
            step = DeductionStep(
                step=1,
                active_clue_ids=("A1",),
                sat_queries=(),
                verdict=("B2", "innocent"),
                newly_revealed_clue=res.revealed,
                kb_counts=KbCounts(9, 0, len(new_state.revealed)),
            )
            if on_step is not None:
                on_step(step, new_state)
            return "solved"

    app = GriductiveApp(engine=engine, agent=_EventCheckingAgent(), step_delay_s=0.0)
    app.start_auto_solve()
    if app._solve_thread is not None:
        app._solve_thread.join(timeout=2.0)

    # Worker ran off the UI thread and did not mutate GUI state directly
    assert worker_thread_ids == [worker_thread_ids[0]]
    assert worker_thread_ids[0] != main_thread_id
    assert "B2" in app.state.unsolved
    assert app.is_auto_solving is True

    # Main-loop consumption applies the step and completion event on the UI thread
    app.run(max_frames=2)
    assert "B2" not in app.state.unsolved
    assert app.is_auto_solving is False


def test_auto_solve_locks_conflicting_actions_while_solving():
    """Manual verdicts, Load, Restart, and Hint are locked while Auto Solve is active."""
    initial_state = make_initial_3x3_state()
    engine = MockEngine(initial_state)
    agent = MockLogicAgent(hint_cell="B2", hint_status="innocent")
    release_worker = threading.Event()
    worker_entered = threading.Event()

    class _BlockingAgent:
        def hint(self, state: PublicState) -> MockHintResult:
            return agent.hint(state)

        def solve(self, solve_engine, *, on_step=None) -> str:
            worker_entered.set()
            release_worker.wait(timeout=2.0)
            return "unknown"

    app = GriductiveApp(engine=engine, agent=_BlockingAgent(), step_delay_s=0.0)
    app.select_cell("B2")
    app.start_auto_solve()
    assert worker_entered.wait(timeout=2.0)

    try:
        # Manual verdict submission, Hint, Load, and Restart must all be blocked
        assert app.submit_verdict("B2", "innocent") is None
        app.handle_key_event(pygame.K_i)
        app.handle_click_event(app.verdict_panel.btn_innocent_rect.center)
        assert "B2" in engine.public_state().unsolved

        assert app.request_hint() is None
        assert agent.hint_calls == 0

        app.handle_click_event(app.controls_bar.btn_load_rect.center)
        app.handle_click_event(app.controls_bar.btn_restart_rect.center)
        app.handle_key_event(pygame.K_l)
        app.handle_key_event(pygame.K_r)
        app.handle_key_event(pygame.K_h)
        assert not app.overlay.is_open
        assert app.is_auto_solving is True
    finally:
        release_worker.set()
        app.stop_auto_solve()


def test_auto_solve_stop_restart_load_stops_worker_cleanly():
    """Stopping, restarting, or loading mid-solve cancels the worker and drops stale events."""
    initial_state = make_initial_3x3_state()

    class _MultiStepEngine(MockEngine):
        def __init__(self, initial: PublicState) -> None:
            super().__init__(initial)
            self.verdict_count = 0
            self.first_verdict_done = threading.Event()

        def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
            if cell in self.state.unsolved and status == "innocent":
                clue = Clue(id=cell, kind="fact", region_cells=(cell,), status="innocent")
                new_proved = (*self.state.proved, (cell, status))
                new_revealed = (
                    *self.state.revealed,
                    RevealedCard(cell=cell, status=status, clue=clue),
                )
                new_unsolved = tuple(c for c in self.state.unsolved if c != cell)
                self.state = PublicState(
                    n=self.state.n,
                    cells=self.state.cells,
                    revealed=new_revealed,
                    proved=new_proved,
                    unsolved=new_unsolved,
                )
                self.verdict_count += 1
                self.first_verdict_done.set()
                return VerdictResult(cell=cell, verdict="ACCEPTED", status=status, revealed=clue)
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

        def load_puzzle(self, source: PublicState) -> None:
            self.initial_state = source
            self.state = source

    class _LoopingAgent:
        def __init__(self) -> None:
            self.submitted_cells: list[Cell] = []
            self.exited = threading.Event()

        def solve(self, solve_engine, *, on_step=None) -> str:
            try:
                step_num = 1
                while True:
                    state = solve_engine.public_state()
                    if not state.unsolved:
                        return "solved"
                    cell = state.unsolved[0]
                    res = solve_engine.submit_verdict(cell, "innocent")
                    self.submitted_cells.append(cell)
                    new_state = solve_engine.public_state()
                    step = DeductionStep(
                        step=step_num,
                        active_clue_ids=("A1",),
                        sat_queries=(),
                        verdict=(cell, "innocent"),
                        newly_revealed_clue=res.revealed,
                        kb_counts=KbCounts(9, 0, len(new_state.revealed)),
                    )
                    if on_step is not None:
                        on_step(step, new_state)
                    step_num += 1
            finally:
                self.exited.set()

    # 1. Stop mid-solve actually halts the loop and joins the worker
    engine = _MultiStepEngine(initial_state)
    agent = _LoopingAgent()
    app = GriductiveApp(engine=engine, agent=agent, step_delay_s=0.25)
    app.start_auto_solve()
    assert engine.first_verdict_done.wait(timeout=2.0)

    app.stop_auto_solve()
    assert agent.exited.is_set()
    assert len(agent.submitted_cells) == 1
    assert len(engine.public_state().unsolved) == len(initial_state.unsolved) - 1
    assert app.is_auto_solving is False
    assert pygame.event.get((AUTO_SOLVE_STEP_EVENT, AUTO_SOLVE_DONE_EVENT)) == []

    # 2. Restart mid-solve stops the worker and restores clean initial state
    engine.first_verdict_done.clear()
    agent2 = _LoopingAgent()
    app.agent = agent2
    app.start_auto_solve()
    assert engine.first_verdict_done.wait(timeout=2.0)
    app.restart()
    assert agent2.exited.is_set()
    assert len(app.state.unsolved) == len(initial_state.unsolved)
    assert app.is_auto_solving is False

    # 3. Load mid-solve stops the old worker and stale events cannot affect a newer run
    engine.first_verdict_done.clear()
    agent3 = _LoopingAgent()
    app.agent = agent3
    app.start_auto_solve()
    assert engine.first_verdict_done.wait(timeout=2.0)

    next_state = PublicState(
        n=2,
        cells=(
            CellInfo("A1", "Alice", "Doctor"),
            CellInfo("B1", "Bob", "Judge"),
            CellInfo("A2", "Charlie", "Clerk"),
            CellInfo("B2", "David", "Guard"),
        ),
        revealed=(),
        proved=(),
        unsolved=("A1", "B1", "A2", "B2"),
    )
    app.load_puzzle(next_state)
    assert agent3.exited.is_set()
    assert app.state.n == 2
    assert app.is_auto_solving is False

    # Inject a stale event from an earlier run_id and ensure a new run ignores it
    stale_step = DeductionStep(
        step=99,
        active_clue_ids=(),
        sat_queries=(),
        verdict=("C3", "innocent"),
        newly_revealed_clue=None,
        kb_counts=KbCounts(9, 0, 1),
    )
    pygame.event.post(
        pygame.event.Event(
            AUTO_SOLVE_STEP_EVENT,
            {"run_id": app._solve_run_id - 1, "step": stale_step, "state": initial_state},
        )
    )
    pygame.event.post(
        pygame.event.Event(
            AUTO_SOLVE_DONE_EVENT,
            {"run_id": app._solve_run_id - 1, "outcome": "solved"},
        )
    )
    app.is_auto_solving = True
    assert app.pump_auto_solve_events() == 0
    assert app.state.n == 2
    assert app.is_auto_solving is True
    app.is_auto_solving = False
    time.sleep(0.01)


def test_gui_boundary_b4_no_cnf_or_dpll():
    """Boundary 4: importing the controls bar must not pull in the encoder or the solver.

    Probed in a clean interpreter: see ``tests/_boundary.py``.
    """
    assert_gui_is_solver_free("griductive.gui.controls")
