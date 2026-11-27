"""Main GUI application shell for Griductive Solver."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Sequence
from typing import Any, Literal

import pygame

from griductive.core.contracts import (
    Cell,
    Clue,
    DeductionStep,
    KbCounts,
    PublicState,
    Status,
    VerdictResult,
)
from griductive.gui.board import BoardRenderer
from griductive.gui.controls import ControlsBar
from griductive.gui.fx import ease_out_cubic, lerp, sub_progress
from griductive.gui.menu import MenuAction, StartMenu
from griductive.gui.overlays import ModalOverlay, PuzzleOption, SolvedStats
from griductive.gui.primitives import draw_crosshairs, draw_keycap
from griductive.gui.puzzle_selector import PuzzleSelectorMenu, SelectorAction
from griductive.gui.theme import (
    BOTTOM_BAR_HEIGHT,
    CARD_CORNER_RADIUS,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_FOOTER_BG,
    COLOR_GRID_CROSSHAIR,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_ELEVATED,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_SECONDARY,
    COLOR_VALUE_CHIP_BG,
    CONTROL_CORNER_RADIUS,
    FPS,
    HEADER_HEIGHT,
    INSPECTOR_PANEL_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_TITLE,
    WINDOW_WIDTH,
    ColorRGB,
    load_font,
)
from griductive.gui.transitions import (
    DEFAULT_TRANSITION_CONFIG,
    SceneTransition,
    TransitionConfig,
)
from griductive.gui.verdict_panel import VerdictPanel

ScreenMode = Literal["menu", "selector", "game"]

AUTO_SOLVE_STEP_EVENT: int = pygame.USEREVENT + 1
AUTO_SOLVE_DONE_EVENT: int = pygame.USEREVENT + 2


class _AutoSolveCancelled(Exception):
    """Internal signal raised on the Auto Solve worker when cancelled."""


class _CancellableEngineProxy:
    """Engine proxy that aborts a cancelled Auto Solve worker before mutating state."""

    def __init__(self, engine: Any, stop_event: threading.Event) -> None:
        self._engine = engine
        self._stop_event = stop_event

    def public_state(self) -> PublicState:
        if self._stop_event.is_set():
            raise _AutoSolveCancelled()
        return self._engine.public_state()

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        if self._stop_event.is_set():
            raise _AutoSolveCancelled()
        return self._engine.submit_verdict(cell, status)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._engine, name)


class GriductiveApp:
    """Pygame application displaying the Griductive start menu, game board, and controls."""

    def __init__(
        self,
        state: PublicState | None = None,
        engine: Any | None = None,
        agent: Any | None = None,
        puzzles: Sequence[PuzzleOption] | None = None,
        active_puzzle_id: str | None = None,
        on_select_puzzle: Callable[[PuzzleOption], None] | None = None,
        show_start_menu: bool = False,
        transition_config: TransitionConfig | None = None,
        step_delay_s: float = 0.0,
    ) -> None:
        """Initialises Pygame window, menus, board renderer, verdict panel, controls, and overlays.

        Args:
            state: Initial PublicState to render.
            engine: Optional game engine instance providing coarse API (Boundary 4).
            agent: Optional deductive logic agent providing hint and solve API (Boundary 4).
            puzzles: Optional catalog of selectable puzzles for the Selector & Load Picker.
            active_puzzle_id: Identifier of the initially loaded puzzle in ``puzzles``.
            on_select_puzzle: Optional callback invoked when the user picks a puzzle option.
            show_start_menu: When True, opens on the Graphic Realism Start Menu before gameplay.
            transition_config: Optional default ``TransitionConfig`` for scene transitions.
            step_delay_s: Optional delay in seconds between Auto Solve step callbacks.
        """
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption(WINDOW_TITLE)
        self.clock = pygame.time.Clock()
        self.is_running = False

        self.engine: Any = engine
        self.agent: Any = agent
        if state is not None:
            self.state: PublicState | None = state
        elif engine is not None and hasattr(engine, "public_state"):
            self.state = engine.public_state()
        else:
            self.state = None

        self._initial_state: PublicState | None = self.state

        # Viewport layout regions framed between 74px top header and 32px bottom bar
        self.workspace_rect = pygame.Rect(
            0,
            HEADER_HEIGHT,
            WINDOW_WIDTH,
            WINDOW_HEIGHT - HEADER_HEIGHT - BOTTOM_BAR_HEIGHT,
        )
        self.side_panel_rect = pygame.Rect(800, 88, INSPECTOR_PANEL_WIDTH, 628)
        self.bottom_bar_rect = pygame.Rect(
            0,
            WINDOW_HEIGHT - BOTTOM_BAR_HEIGHT,
            WINDOW_WIDTH,
            BOTTOM_BAR_HEIGHT,
        )

        self.board_renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
        self.telemetry_row_rects = self._build_telemetry_row_rects()
        self.verdict_panel = VerdictPanel(pygame.Rect(800, 212, INSPECTOR_PANEL_WIDTH, 496))
        viewport_rect = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
        self.controls_bar = ControlsBar(pygame.Rect(0, 0, WINDOW_WIDTH, HEADER_HEIGHT))
        self.overlay = ModalOverlay(viewport_rect)
        self.start_menu = StartMenu(viewport_rect)
        self.scene_transition = SceneTransition(
            transition_config if transition_config is not None else DEFAULT_TRANSITION_CONFIG
        )
        self.screen_mode: ScreenMode = "menu" if show_start_menu else "game"

        self.selected_cell: Cell | None = None
        self.selected_clue: Clue | None = None
        self.highlight_cells: set[str] = set()
        self.hinted_cell: Cell | None = None

        self.hint_message: str | None = None
        self.is_auto_solving: bool = False
        self.step_delay_s: float = max(0.0, float(step_delay_s))
        self._solve_run_id: int = 0
        self._solve_stop_event: threading.Event | None = None
        self._solve_thread: threading.Thread | None = None

        # Puzzle archive catalog & session completion telemetry
        self._puzzle_options: tuple[PuzzleOption, ...] = tuple(puzzles) if puzzles else ()
        self.active_puzzle_id: str | None = (
            active_puzzle_id
            if active_puzzle_id is not None
            else (self._puzzle_options[0].puzzle_id if self._puzzle_options else None)
        )
        self.puzzle_selector = PuzzleSelectorMenu(
            viewport_rect,
            options=self._puzzle_options,
            active_puzzle_id=self.active_puzzle_id,
        )
        self._on_select_puzzle: Callable[[PuzzleOption], None] | None = on_select_puzzle
        self._session_steps: int = 0
        self._session_elapsed_s: float = 0.0
        self._solved_banner_shown: bool = False

        # Bundled Graphic Realism display font for empty-state placeholder
        self._font_title = load_font("display", 22)

        # Double-buffered render caches for smooth entrance animation blending
        self._side_panel_buffer: pygame.Surface | None = None
        self._header_buffer: pygame.Surface | None = None

    @property
    def is_in_menu(self) -> bool:
        """Returns True while the application is displaying the Main Start Menu."""
        return self.screen_mode == "menu"

    @property
    def is_in_selector(self) -> bool:
        """Returns True while the application is displaying the Puzzle Selector screen."""
        return self.screen_mode == "selector"

    @property
    def is_transitioning(self) -> bool:
        """Returns True while a scene transition animation is playing."""
        return self.scene_transition.is_active

    def _begin_scene_transition(
        self,
        apply_target: Callable[[], None],
        *,
        accent_color: ColorRGB | None = None,
        title: str | None = None,
        subtitle: str | None = None,
        animate: bool = True,
    ) -> None:
        """Runs ``apply_target`` via ``scene_transition`` (or immediately if ``animate=False``)."""
        if not animate:
            self.scene_transition.finish()
            apply_target()
            return

        # Render current scene cleanly into a frozen snapshot before starting slide-in
        snapshot = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        self._render_active_scene(snapshot, mouse_pos=pygame.mouse.get_pos())
        base = self.scene_transition.default_config
        cfg = TransitionConfig(
            style=base.style,
            enter_duration_s=base.enter_duration_s,
            hold_duration_s=base.hold_duration_s,
            exit_duration_s=base.exit_duration_s,
            direction=base.direction,
            accent_color=base.accent_color if accent_color is None else accent_color,
            title=base.title if title is None else title,
            subtitle=base.subtitle if subtitle is None else subtitle,
        )
        self.scene_transition.start(snapshot, apply_target, config=cfg)

    def start_game(
        self,
        option: PuzzleOption | None = None,
        *,
        animate: bool = False,
    ) -> None:
        """Transitions into the active deduction board (optionally loading ``option``)."""

        def _apply() -> None:
            if option is not None:
                self.select_puzzle_option(option)
            self.screen_mode = "game"
            self._session_elapsed_s = 0.0
            self.start_menu.finish_animations()
            self.puzzle_selector.finish_animations()
            if animate:
                self.board_renderer.trigger_intro_cascade()

        self._begin_scene_transition(
            _apply,
            accent_color=COLOR_ACCENT_CYAN,
            title="GRIDUCTIVE // SECTOR DEPLOYMENT",
            subtitle="INITIALIZING TACTICAL LOGIC MATRIX",
            animate=animate,
        )

    def open_puzzle_selector(self, *, animate: bool = False) -> None:
        """Transitions to the Puzzle Selector screen, pausing Auto Solve and closing overlays."""
        self.stop_auto_solve()

        def _apply() -> None:
            self.overlay.close()
            self.puzzle_selector.set_options(
                self._puzzle_options,
                active_puzzle_id=self.active_puzzle_id,
            )
            self.puzzle_selector.reset(active_puzzle_id=self.active_puzzle_id)
            self.screen_mode = "selector"

        self._begin_scene_transition(_apply, animate=animate)

    def open_start_menu(self, *, animate: bool = False) -> None:
        """Returns to the Main Start Menu, pausing Auto Solve and dismissing active overlays."""
        self.stop_auto_solve()

        def _apply() -> None:
            self.overlay.close()
            self.start_menu.reset()
            if animate:
                self.start_menu.finish_animations()
            self.screen_mode = "menu"

        self._begin_scene_transition(_apply, animate=animate)

    def open_pause_menu(self) -> None:
        """Opens the in-game Pause Menu overlay (Continue / Puzzle Selector / Main Menu)."""
        self.stop_auto_solve()
        self.overlay.open_pause_menu()

    @property
    def puzzle_options(self) -> tuple[PuzzleOption, ...]:
        """Returns the registered puzzle archive options shown in the Selector and Load Picker."""
        return self._puzzle_options

    def set_puzzles(
        self,
        puzzles: Sequence[PuzzleOption],
        active_puzzle_id: str | None = None,
    ) -> None:
        """Registers selectable puzzle options for the Puzzle Selector and Load Picker."""
        self._puzzle_options = tuple(puzzles)
        if active_puzzle_id is not None:
            self.active_puzzle_id = active_puzzle_id
        elif self._puzzle_options and self.active_puzzle_id is None:
            self.active_puzzle_id = self._puzzle_options[0].puzzle_id
        self.puzzle_selector.set_options(
            self._puzzle_options,
            active_puzzle_id=self.active_puzzle_id,
        )

    def move_selection(self, d_row: int, d_col: int) -> Cell | None:
        """Moves the selected cell by ``(d_row, d_col)`` across the N x N grid.

        Syncs directly with ``BoardRenderer``'s animated 120 ms selection reticle.
        Selects ``'A1'`` if no cell is currently selected.
        """
        if self.state is None or self.state.n <= 0:
            return None

        n = self.state.n
        if self.selected_cell is None or len(self.selected_cell) < 2:
            target: Cell = "A1"
            self.select_cell(target)
            return target

        col_idx = ord(self.selected_cell[0].upper()) - ord("A")
        try:
            row_num = int(self.selected_cell[1:])
        except ValueError:
            row_num = 1

        new_col = max(0, min(n - 1, col_idx + int(d_col)))
        new_row = max(1, min(n, row_num + int(d_row)))
        target = f"{chr(ord('A') + new_col)}{new_row}"
        self.select_cell(target)
        return target

    def _build_telemetry_row_rects(self) -> dict[str, tuple[pygame.Rect, pygame.Rect]]:
        """Computes left (65% label) and right (35% silver value chip) rects for telemetry rows."""
        panel = self.side_panel_rect
        pad_x = 12
        row_w = panel.width - pad_x * 2
        left_w = int(row_w * 0.65)
        right_w = row_w - left_w
        row_h = 24
        row_gap = 4
        start_y = panel.y + 30

        rows: dict[str, tuple[pygame.Rect, pygame.Rect]] = {}
        for idx, key in enumerate(("SOLVED", "UNSOLVED", "CLUES")):
            y = start_y + idx * (row_h + row_gap)
            left_rect = pygame.Rect(panel.x + pad_x, y, left_w, row_h)
            right_rect = pygame.Rect(left_rect.right, y, right_w, row_h)
            rows[key] = (left_rect, right_rect)
        return rows

    def set_state(self, state: PublicState) -> None:
        """Updates the displayed PublicState."""
        self.state = state
        if self._initial_state is None:
            self._initial_state = state

    def select_cell(self, cell: Cell | None) -> None:
        """Selects a cell for interaction, verdict submission, or clue highlighting (§4.1, #49).

        If the selected cell holds a revealed clue, highlights exactly the cells it
        references or counts (clue.region_cells) without any view-level grammar derivation (B4).
        """
        self.selected_cell = cell
        self.verdict_panel.set_selected_cell(cell)
        if cell != self.hinted_cell:
            self.hinted_cell = None

        if cell is None or self.state is None:
            self.selected_clue = None
            self.highlight_cells.clear()
            return

        # Check if selected card holds a revealed clue (§4.1, Issue #49)
        clue = BoardRenderer.get_revealed_clue(cell, self.state)
        if clue is not None:
            self.selected_clue = clue
            # Region cells come directly from Clue.region_cells (Boundary 4)
            self.highlight_cells = set(clue.region_cells)
        else:
            self.selected_clue = None
            self.highlight_cells = {cell}

    def select_clue(self, clue: Clue | None) -> None:
        """Selects a revealed clue directly and highlights its referenced region cells (B4)."""
        self.selected_clue = clue
        if clue is not None:
            self.selected_cell = clue.id
            self.verdict_panel.set_selected_cell(clue.id)
            self.highlight_cells = set(clue.region_cells)
        else:
            self.selected_cell = None
            self.verdict_panel.set_selected_cell(None)
            self.highlight_cells.clear()

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult | None:
        """Submits a verdict to the engine and updates GUI state and feedback (§4.1, ADR-009).

        Follows the single reveal path (Boundary 4): the Engine atomically transitions status
        and reveals the card on ACCEPTED verdicts. The GUI never calls a separate reveal method.

        Args:
            cell: The cell id being called (e.g. 'B2').
            status: The accused allegiance ('criminal' or 'innocent').

        Returns:
            The VerdictResult from the engine, or None if no engine attached.
        """
        if self.is_auto_solving:
            self.hint_message = "Auto Solve running: pause before submitting manual verdicts."
            return None
        if self.engine is None or not hasattr(self.engine, "submit_verdict"):
            return None

        previously_revealed = (
            {rc.cell for rc in self.state.revealed} if self.state is not None else set()
        )
        was_unsolved = len(self.state.unsolved) > 0 if self.state is not None else False

        result: VerdictResult = self.engine.submit_verdict(cell, status)
        if hasattr(self.engine, "public_state"):
            self.state = self.engine.public_state()

        # Trigger card flip + proof pulse on newly revealed cards, or refusal border flash
        newly_revealed: set[Cell] = set()
        if self.state is not None:
            newly_revealed = {rc.cell for rc in self.state.revealed} - previously_revealed
            for flipped_cell in newly_revealed:
                self.board_renderer.trigger_card_flip(flipped_cell)
                if flipped_cell == self.hinted_cell:
                    self.hinted_cell = None

        if result.verdict == "ACCEPTED":
            self._session_steps += 1
            if self.selected_cell == cell or (
                self.selected_cell is not None and self.selected_cell in newly_revealed
            ):
                self.select_cell(self.selected_cell)
        elif result.verdict in ("NOT_PROVABLE", "CONTRADICTED"):
            self.board_renderer.trigger_cell_refusal(cell, result.verdict)

        # Find character display name from public state
        char_name = cell
        if self.state is not None:
            info = next((c for c in self.state.cells if c.id == cell), None)
            if info is not None:
                char_name = info.name

        self.verdict_panel.create_feedback(
            cell=cell,
            character_name=char_name,
            status=status,
            result=result,
        )

        # Open Puzzle Solved banner once the final unsolved card flips
        if was_unsolved and self.state is not None and len(self.state.unsolved) == 0:
            self._trigger_puzzle_solved(mode="MANUAL")
        return result

    def on_auto_solve_step(
        self,
        step: DeductionStep,
        new_state: PublicState,
    ) -> None:
        """Processes one Auto Solve step callback, updating state and flipping revealed cards.

        Follows the single reveal path (ADR-009, Boundary 4): reads the updated PublicState
        and triggers card flip animations without invoking any separate reveal operations.

        Args:
            step: DeductionStep containing active queries, proved verdict, and newly revealed clue.
            new_state: Updated PublicState emitted by the engine after the step.
        """
        previously_revealed = (
            {rc.cell for rc in self.state.revealed} if self.state is not None else set()
        )
        was_unsolved = len(self.state.unsolved) > 0 if self.state is not None else False
        self.state = new_state

        newly_revealed = {rc.cell for rc in new_state.revealed} - previously_revealed
        for flipped_cell in newly_revealed:
            self.board_renderer.trigger_card_flip(flipped_cell)

        if step.verdict is not None:
            self._session_steps += 1
            cell, _ = step.verdict
            self.select_cell(cell)

        if was_unsolved and len(new_state.unsolved) == 0:
            self._trigger_puzzle_solved(mode="AUTO SOLVE")

    def _trigger_puzzle_solved(self, mode: str = "MANUAL") -> None:
        """Opens the full-width Puzzle Solved banner once when all cards are proved."""
        if self._solved_banner_shown or self.state is None:
            return
        self._solved_banner_shown = True
        total_cells = self.state.n * self.state.n
        stats = SolvedStats(
            board_size=self.state.n,
            total_cells=total_cells,
            steps=self._session_steps,
            elapsed_s=self._session_elapsed_s,
            clues_revealed=len(self.state.revealed),
            mode=mode,
        )
        self.overlay.open_solved(stats)

    def _has_progress(self) -> bool:
        """Returns True if the player has made deductions beyond the initial board state."""
        if self.state is None:
            return False
        if self._session_steps > 0:
            return True
        if self._initial_state is not None:
            return len(self.state.revealed) > len(self._initial_state.revealed)
        return False

    def open_load_picker(self) -> None:
        """Opens the Load Puzzle Picker overlay with registered archive entries."""
        if self.is_auto_solving:
            self.hint_message = "Auto Solve running: pause before loading another puzzle."
            return
        self.stop_auto_solve()
        self.overlay.open_load_picker(
            self._puzzle_options,
            active_puzzle_id=self.active_puzzle_id,
        )

    def open_confirm_exit(self) -> None:
        """Opens the full-width Confirm Exit overlay."""
        self.overlay.open_confirm_exit()

    def open_confirm_restart(self) -> None:
        """Opens the full-width Confirm Restart overlay."""
        if self.is_auto_solving:
            self.hint_message = "Auto Solve running: pause before restarting."
            return
        self.overlay.open_confirm_restart()

    def dismiss_overlay(self) -> None:
        """Closes any currently active modal overlay."""
        self.overlay.close()

    def select_puzzle_option(self, option: PuzzleOption, *, animate: bool = False) -> None:
        """Loads a chosen ``PuzzleOption`` from the archive picker and resets UI state."""
        self.stop_auto_solve()
        self.overlay.close()
        self.active_puzzle_id = option.puzzle_id

        if self._on_select_puzzle is not None:
            self._on_select_puzzle(option)
            if self.engine is not None and hasattr(self.engine, "public_state"):
                self.state = self.engine.public_state()
                self._initial_state = self.state
            self._reset_session_ui(f"Loaded puzzle: {option.title}.")
            if animate:
                self.board_renderer.trigger_intro_cascade()
            return

        source = option.source() if callable(option.source) else option.source
        self.load_puzzle(source, animate=animate)
        self.hint_message = f"Loaded puzzle: {option.title}."

    def load_next_puzzle(self, *, animate: bool = True) -> None:
        """Cycles to the next puzzle in the archive catalog, or restarts if only one exists."""
        if len(self._puzzle_options) > 1:
            current_idx = 0
            for idx, opt in enumerate(self._puzzle_options):
                if opt.puzzle_id == self.active_puzzle_id:
                    current_idx = idx
                    break
            next_opt = self._puzzle_options[(current_idx + 1) % len(self._puzzle_options)]
            self.select_puzzle_option(next_opt, animate=animate)
        elif len(self._puzzle_options) == 1:
            self.select_puzzle_option(self._puzzle_options[0], animate=animate)
        else:
            self.restart(animate=animate)

    def _reset_session_ui(self, message: str) -> None:
        """Clears selection, highlights, feedback, telemetry counters, and overlays."""
        self.overlay.close()
        self.select_cell(None)
        self.highlight_cells.clear()
        self.hinted_cell = None
        self.verdict_panel.set_selected_cell(None)
        self.verdict_panel.set_feedback(None)
        self._session_steps = 0
        self._session_elapsed_s = 0.0
        self._solved_banner_shown = False
        # Preserve any active scene transition so Hold -> Exit completes smoothly after loading
        self.finish_animations(include_transition=False)
        self.hint_message = message

    def load_puzzle(self, puzzle_source: Any = None, *, animate: bool = False) -> None:
        """Loads a puzzle and resets game state (§4.1, Issue #50).

        Args:
            puzzle_source: PublicState instance, puzzle dictionary, file path, or None.
            animate: Whether to trigger the tactical board entrance cascade animation.
        """
        self.stop_auto_solve()

        if isinstance(puzzle_source, PublicState):
            self.state = puzzle_source
            self._initial_state = puzzle_source
        elif self.engine is not None and puzzle_source is not None:
            if hasattr(self.engine, "load_puzzle"):
                self.engine.load_puzzle(puzzle_source)
            elif hasattr(self.engine, "load"):
                self.engine.load(puzzle_source)
            if hasattr(self.engine, "public_state"):
                self.state = self.engine.public_state()
                self._initial_state = self.state

        self._reset_session_ui("Puzzle loaded successfully.")
        if animate:
            self.board_renderer.trigger_intro_cascade()

    def restart(self, *, animate: bool = False) -> None:
        """Restarts the puzzle, returning the board to initial revealed cards (§4.1, Issue #50).

        Wipes all proved verdicts and recent deductions, leaving no trace of the previous run.
        """
        self.stop_auto_solve()

        if self.engine is not None and hasattr(self.engine, "restart"):
            self.engine.restart()
            if hasattr(self.engine, "public_state"):
                self.state = self.engine.public_state()
        elif self._initial_state is not None:
            self.state = self._initial_state

        self._reset_session_ui("Board restarted to initial state.")
        if animate:
            self.board_renderer.trigger_intro_cascade()

    @staticmethod
    def _extract_hint_verdict(hint_result: Any) -> tuple[str, Cell | None, Status | None]:
        """Normalizes tuple, ``HintResult``, or dict payloads into ``(outcome, cell, status)``."""
        if hint_result is None:
            return "UNKNOWN", None, None
        if isinstance(hint_result, tuple):
            if len(hint_result) >= 2:
                return "FORCED", hint_result[0], hint_result[1]
            return "UNKNOWN", None, None
        if hasattr(hint_result, "outcome"):
            return (
                str(getattr(hint_result, "outcome")),
                getattr(hint_result, "cell", None),
                getattr(hint_result, "status", None),
            )
        if hasattr(hint_result, "forced_cell"):
            return (
                "FORCED",
                getattr(hint_result, "forced_cell", None),
                getattr(hint_result, "status", None),
            )
        if isinstance(hint_result, dict):
            return (
                str(hint_result.get("outcome", "FORCED")),
                hint_result.get("cell") or hint_result.get("forced_cell"),
                hint_result.get("status"),
            )
        return "UNKNOWN", None, None

    def request_hint(self) -> Any:
        """Surfaces a forced character and/or relevant clue from the logic agent (§4.1, §4.4).

        Queries the agent's hint() API without altering game state, selecting and highlighting
        the forced character on the board.
        """
        if self.is_auto_solving:
            self.hint_message = "Auto Solve running: pause before requesting a hint."
            return None
        if self.state is None:
            self.hint_message = "HINT: No puzzle loaded."
            return None

        hint_provider = self.agent or self.engine
        if hint_provider is None or not hasattr(hint_provider, "hint"):
            self.hint_message = "HINT: No logic agent attached."
            return None

        hint_result = hint_provider.hint(self.state) if self.agent else hint_provider.hint()
        outcome, cell, status = self._extract_hint_verdict(hint_result)

        if outcome == "FORCED" and cell is not None:
            self.hinted_cell = cell
            self.select_cell(cell)
            self.highlight_cells = {cell}
            st_text = f" as {status.upper()}" if status else ""
            self.hint_message = f"HINT: Cell {cell} is logically forced{st_text}!"
        elif outcome == "SOLVED":
            self.hinted_cell = None
            self.hint_message = "HINT: Puzzle is already fully solved."
        elif outcome == "UNKNOWN":
            self.hinted_cell = None
            self.hint_message = "HINT: No forced moves available (deduction stalled)."
        elif outcome == "INCONSISTENT":
            self.hinted_cell = None
            self.hint_message = "HINT: Inconsistency detected in current state."
        else:
            self.hinted_cell = None
            self.hint_message = "HINT: No hint available."

        return hint_result

    def step_auto_solve(self) -> bool:
        """Executes a single step of Auto Solve without blocking the UI thread (B4).

        Returns:
            True if a step was successfully taken; False if solve is complete or halted.
        """
        if self.state is None:
            self.is_auto_solving = False
            return False

        solver = self.agent or self.engine
        if solver is None:
            self.is_auto_solving = False
            return False

        if hasattr(solver, "step"):
            step_res = solver.step(self.state) if self.agent else solver.step()
            if step_res is None:
                self.is_auto_solving = False
                self.hint_message = "Auto Solve finished: no further moves."
                return False
            step, new_state = step_res
        elif self.agent is not None and hasattr(self.agent, "hint") and self.engine is not None:
            if len(self.state.unsolved) == 0:
                self.is_auto_solving = False
                self.hint_message = "Auto Solve finished: no further moves."
                return False
            outcome, cell, status = self._extract_hint_verdict(self.agent.hint(self.state))
            if outcome != "FORCED" or cell is None or status is None:
                self.is_auto_solving = False
                self.hint_message = "Auto Solve finished: no further moves."
                return False
            active_clue_ids = tuple(rc.clue.id for rc in self.state.revealed)
            result: VerdictResult = self.engine.submit_verdict(cell, status)
            if result.verdict != "ACCEPTED":
                self.is_auto_solving = False
                self.hint_message = f"Auto Solve stopped: {result.verdict}."
                return False
            new_state = (
                self.engine.public_state()
                if hasattr(self.engine, "public_state")
                else self.state
            )
            revealed_clue = result.revealed
            if revealed_clue is None:
                revealed_clue = next(
                    (rc.clue for rc in new_state.revealed if rc.cell == cell), None
                )
            step = DeductionStep(
                step=self._session_steps + 1,
                active_clue_ids=active_clue_ids,
                sat_queries=(),
                verdict=(cell, status),
                newly_revealed_clue=revealed_clue,
                kb_counts=KbCounts(
                    primary_vars=new_state.n * new_state.n,
                    aux_vars=0,
                    clause_count=len(new_state.revealed),
                ),
            )
        else:
            self.is_auto_solving = False
            return False

        self.on_auto_solve_step(step, new_state)

        if len(new_state.unsolved) == 0:
            self.is_auto_solving = False
            self.hint_message = "Auto Solve complete! All cards solved."
        else:
            self.hint_message = f"Auto Solve step {step.step} proved {step.verdict}."
        return True

    @staticmethod
    def _post_solve_event(event_type: int, payload: dict[str, Any]) -> None:
        """Posts an Auto Solve event to Pygame's queue if the video/event loop is initialized."""
        if not pygame.get_init():
            return
        try:
            pygame.event.post(pygame.event.Event(event_type, payload))
        except pygame.error:
            pass

    def _join_solve_worker(self) -> None:
        """Waits for the active Auto Solve worker thread (if any) to exit cleanly."""
        thread = self._solve_thread
        self._solve_thread = None
        self._solve_stop_event = None
        if thread is not None and thread is not threading.current_thread() and thread.is_alive():
            thread.join()

    def handle_auto_solve_event(self, event: pygame.event.Event) -> bool:
        """Consumes a queued Auto Solve event on the UI thread (ADR-002 §2, ADR-009)."""
        if event.type == AUTO_SOLVE_STEP_EVENT:
            if getattr(event, "run_id", None) != self._solve_run_id or not self.is_auto_solving:
                return False
            step: DeductionStep = event.step
            new_state: PublicState = event.state
            self.on_auto_solve_step(step, new_state)
            if len(new_state.unsolved) == 0:
                self.hint_message = "Auto Solve complete! All cards solved."
            else:
                self.hint_message = f"Auto Solve step {step.step} proved {step.verdict}."
            return True

        if event.type == AUTO_SOLVE_DONE_EVENT:
            if getattr(event, "run_id", None) != self._solve_run_id:
                return False
            self.is_auto_solving = False
            self._solve_thread = None
            self._solve_stop_event = None
            outcome = getattr(event, "outcome", None)
            if self.state is not None and len(self.state.unsolved) == 0:
                self.hint_message = "Auto Solve complete! All cards solved."
            elif outcome in ("unknown", "inconsistent", "NOT_PROVABLE", "CONTRADICTED"):
                self.hint_message = f"Auto Solve stopped: {outcome}."
            return True

        return False

    def pump_auto_solve_events(self) -> int:
        """Drains pending Auto Solve events from the Pygame queue on the UI thread."""
        if not pygame.get_init():
            return 0
        handled = 0
        for event in pygame.event.get((AUTO_SOLVE_STEP_EVENT, AUTO_SOLVE_DONE_EVENT)):
            if self.handle_auto_solve_event(event):
                handled += 1
        return handled

    def start_auto_solve(self) -> None:
        """Starts Auto Solve on one worker thread, posting step events to the UI queue."""
        if self.is_auto_solving:
            return
        if self.state is None or len(self.state.unsolved) == 0:
            self.hint_message = "Puzzle already solved."
            return

        self._join_solve_worker()

        solver = self.agent or self.engine
        if solver is not None and hasattr(solver, "solve"):
            self._solve_run_id += 1
            run_id = self._solve_run_id
            stop_event = threading.Event()
            self._solve_stop_event = stop_event
            self.is_auto_solving = True
            self.hint_message = "Auto Solve running..."

            step_delay_s = self.step_delay_s
            engine_ref = self.engine
            state_ref = self.state
            use_engine = self.agent is not None and engine_ref is not None

            def _worker() -> None:
                cancelled = False
                outcome: Any = None

                def _callback(step: DeductionStep, new_state: PublicState) -> None:
                    if stop_event.is_set():
                        raise _AutoSolveCancelled()
                    self._post_solve_event(
                        AUTO_SOLVE_STEP_EVENT,
                        {"run_id": run_id, "step": step, "state": new_state},
                    )
                    if (
                        step_delay_s > 0.0
                        and len(new_state.unsolved) > 0
                        and stop_event.wait(step_delay_s)
                    ):
                        raise _AutoSolveCancelled()

                try:
                    target = (
                        _CancellableEngineProxy(engine_ref, stop_event)
                        if use_engine
                        else state_ref
                    )
                    outcome = solver.solve(target, on_step=_callback)
                except _AutoSolveCancelled:
                    cancelled = True
                finally:
                    if not cancelled and not stop_event.is_set():
                        self._post_solve_event(
                            AUTO_SOLVE_DONE_EVENT,
                            {"run_id": run_id, "outcome": outcome},
                        )

            thread = threading.Thread(target=_worker, daemon=True)
            self._solve_thread = thread
            thread.start()
        elif solver is not None and (hasattr(solver, "step") or hasattr(solver, "hint")):
            self.step_auto_solve()

    def stop_auto_solve(self) -> None:
        """Cancels any active Auto Solve worker, drops stale events, and joins the thread."""
        self._solve_run_id += 1
        if self._solve_stop_event is not None:
            self._solve_stop_event.set()
        self.is_auto_solving = False
        self._join_solve_worker()
        if pygame.get_init():
            try:
                pygame.event.clear((AUTO_SOLVE_STEP_EVENT, AUTO_SOLVE_DONE_EVENT))
            except pygame.error:
                pass

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
    ) -> None:
        """Deterministically advances all GUI component animations by ``dt`` seconds."""
        elapsed = max(0.0, float(dt))
        cursor = mouse_pos if mouse_pos is not None else pygame.mouse.get_pos()

        if self.scene_transition.is_active:
            self.scene_transition.update(elapsed)
            return

        if self.is_in_menu:
            self.start_menu.update_animations(dt=elapsed, mouse_pos=cursor)
            return

        if self.is_in_selector:
            self.puzzle_selector.update_animations(dt=elapsed, mouse_pos=cursor)
            return

        # When a modal overlay is open, suppress hover states behind the backdrop
        bg_cursor = (-1, -1) if self.overlay.is_open else cursor

        if not self.overlay.is_open and self.state is not None and len(self.state.unsolved) > 0:
            self._session_elapsed_s += elapsed

        self.controls_bar.update_animations(
            dt=elapsed,
            mouse_pos=bg_cursor,
            is_solving=self.is_auto_solving,
        )

        can_submit = False
        if not self.is_auto_solving and self.state is not None and self.selected_cell is not None:
            can_submit = (
                self.selected_cell in self.state.unsolved
                and self.selected_cell not in dict(self.state.proved)
            )
        self.verdict_panel.update_animations(
            dt=elapsed,
            mouse_pos=bg_cursor,
            can_submit=can_submit,
        )
        self.board_renderer.update_animations(dt=elapsed)
        if self.overlay.is_open:
            self.overlay.update_animations(dt=elapsed, mouse_pos=cursor)

    def finish_animations(self, *, include_transition: bool = True) -> None:
        """Immediately completes/clears active animations across transitions, menus, and board."""
        if include_transition:
            self.scene_transition.finish()
        self.start_menu.finish_animations()
        self.puzzle_selector.finish_animations()
        self.board_renderer.finish_animations()
        self.verdict_panel.finish_animations()
        self.controls_bar.finish_animations()
        self.overlay.finish_animations()

    def _render_active_scene(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws the currently active screen (menu, selector, or gameplay) onto ``surface``."""
        if self.is_in_menu:
            self.start_menu.render(
                surface,
                mouse_pos=mouse_pos,
                puzzle_count=len(self._puzzle_options),
                active_grid_size=self.state.n if self.state is not None else None,
            )
            return

        if self.is_in_selector:
            self.puzzle_selector.render(surface, mouse_pos=mouse_pos)
            return

        bg_mouse_pos = (-1, -1) if self.overlay.is_open else mouse_pos
        surface.fill(COLOR_BG)

        # Viewport corner registration crosshairs on the obsidian workspace frame
        draw_crosshairs(
            surface,
            self.workspace_rect,
            inset=14,
            size=12,
            color=COLOR_GRID_CROSSHAIR,
        )

        # 1. Top 74px Obsidian Header & ControlsBar
        self._render_header(mouse_pos=bg_mouse_pos, target=surface)

        # 2. Main Board Grid & Right Side Inspector
        if self.state is not None:
            self.board_renderer.render(
                surface,
                self.state,
                highlight_cells=self.highlight_cells,
                selected_cell=self.selected_cell,
                hint_cell=self.hinted_cell,
                clue_source_cell=self.selected_clue.id if self.selected_clue else None,
                advance_animations=False,
            )
            self._render_side_panel(mouse_pos=bg_mouse_pos, target=surface)
        else:
            self._render_empty_state(target=surface)

        # 3. Bottom 32px Shortcut Utility Bar
        self._render_bottom_bar(target=surface)

        # 4. Active Full-Width Modal Overlay (Puzzle Solved / Load Picker / Pause / Confirm)
        if self.overlay.is_open:
            self.overlay.render(surface, mouse_pos=mouse_pos)

    def render_frame(self, dt: float | None = None) -> None:
        """Draws a single frame to the screen surface and advances deterministic animations."""
        frame_dt = (1.0 / FPS) if dt is None else max(0.0, float(dt))
        mouse_pos = pygame.mouse.get_pos()
        scene_cursor = (-1, -1) if self.scene_transition.is_active else mouse_pos

        should_render_live_scene = (
            not self.scene_transition.is_active
            or self.scene_transition.phase == "exit"
            or (self.scene_transition.phase == "enter" and not self.scene_transition.has_snapshot)
        )
        if should_render_live_scene:
            self._render_active_scene(self.screen, mouse_pos=scene_cursor)
        if self.scene_transition.is_active:
            self.scene_transition.render(self.screen)

        pygame.display.flip()
        self.update_animations(dt=frame_dt, mouse_pos=mouse_pos)

    def _build_board_meta(self) -> str | None:
        """Formats compact board/KB telemetry metadata for the top header pill."""
        if self.state is None:
            return None
        total = self.state.n * self.state.n
        revealed = len(self.state.revealed)
        return f"{self.state.n}x{self.state.n} GRID // KB {revealed:02d}/{total:02d}"

    def _render_header(
        self,
        mouse_pos: tuple[int, int] | None = None,
        target: pygame.Surface | None = None,
    ) -> None:
        """Draws the 74px Graphic Realism header bar, controls, and ticker strip."""
        surface = target if target is not None else self.screen
        cursor = mouse_pos if mouse_pos is not None else pygame.mouse.get_pos()

        intro = self.board_renderer.intro_progress
        if intro < 1.0:
            raw_hdr = sub_progress(intro, 0.0, 0.45)
            eased_hdr = ease_out_cubic(raw_hdr)
            hdr_dy = int(round(lerp(-16.0, 0.0, eased_hdr)))
            hdr_alpha = int(round(lerp(0.0, 255.0, eased_hdr)))

            if (
                self._header_buffer is None
                or self._header_buffer.get_size() != (WINDOW_WIDTH, HEADER_HEIGHT)
            ):
                self._header_buffer = pygame.Surface(
                    (WINDOW_WIDTH, HEADER_HEIGHT), pygame.SRCALPHA
                )
            self._header_buffer.fill((0, 0, 0, 0))
            self.controls_bar.render(
                self._header_buffer,
                mouse_pos=cursor,
                is_solving=self.is_auto_solving,
                status_message=self.hint_message,
                board_meta=self._build_board_meta(),
            )
            if hdr_alpha < 255:
                hdr_copy = self._header_buffer.copy()
                hdr_copy.set_alpha(hdr_alpha)
                surface.blit(hdr_copy, (0, hdr_dy))
            else:
                surface.blit(self._header_buffer, (0, hdr_dy))
            return

        self.controls_bar.render(
            surface,
            mouse_pos=cursor,
            is_solving=self.is_auto_solving,
            status_message=self.hint_message,
            board_meta=self._build_board_meta(),
        )

    def _render_bottom_bar(self, target: pygame.Surface | None = None) -> None:
        """Draws the 32px bottom shortcut utility bar and Boundary-4 engine tag."""
        surface = target if target is not None else self.screen
        bar = self.bottom_bar_rect

        intro = self.board_renderer.intro_progress
        if intro < 1.0:
            raw_bot = sub_progress(intro, 0.35, 0.85)
            if raw_bot <= 0.0:
                return
            eased_bot = ease_out_cubic(raw_bot)
            bot_dy = int(round(lerp(12.0, 0.0, eased_bot)))
            bar = bar.move(0, bot_dy)

        pygame.draw.rect(surface, COLOR_FOOTER_BG, bar)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (bar.left, bar.top),
            (bar.right, bar.top),
            width=1,
        )

        shortcuts = (
            ("LMB", "Select"),
            ("ARROWS", "Move"),
            ("I", "Innocent"),
            ("C", "Criminal"),
            ("H", "Hint"),
            ("A", "Auto Solve"),
            ("R", "Restart"),
            ("Esc", "Pause"),
        )

        font_lbl = load_font("mono", 11)
        x = bar.x + 28
        cy = bar.centery

        for key_text, desc in shortcuts:
            cap_rect = draw_keycap(
                surface,
                (x, cy - 8),
                key_text,
                bg_color=COLOR_INVERT_BG,
                text_color=COLOR_INK_DARK,
                height=16,
                min_width=16,
                padding_x=4,
                font_size=10,
            )
            lbl_surf = font_lbl.render(desc, True, COLOR_TEXT_SECONDARY)
            lbl_rect = lbl_surf.get_rect(midleft=(cap_rect.right + 5, cy))
            surface.blit(lbl_surf, lbl_rect)
            x = lbl_rect.right + 12

        # Right-aligned DPLL // BOUNDARY-4 engine mode tag
        font_tag = load_font("mono_bold", 11)
        tag_surf = font_tag.render("DPLL // BOUNDARY-4", True, COLOR_TEXT_MUTED)
        tag_rect = tag_surf.get_rect(midright=(bar.right - 28, cy))
        surface.blit(tag_surf, tag_rect)

        pip_rect = pygame.Rect(tag_rect.left - 10, cy - 2, 4, 4)
        pygame.draw.rect(surface, COLOR_ACCENT_CYAN, pip_rect)

    def _render_side_panel(
        self,
        mouse_pos: tuple[int, int] | None = None,
        target: pygame.Surface | None = None,
    ) -> None:
        """Draws the floating Obsidian Inspector card, telemetry split-rows, and verdict panel."""
        assert self.state is not None
        surface = target if target is not None else self.screen
        panel_rect = self.side_panel_rect

        intro = self.board_renderer.intro_progress
        if intro < 1.0:
            raw_side = sub_progress(intro, 0.12, 0.85)
            if raw_side <= 0.0:
                return
            eased_side = ease_out_cubic(raw_side)
            slide_dx = int(round(lerp(32.0, 0.0, eased_side)))
            side_alpha = int(round(lerp(0.0, 255.0, eased_side)))

            if (
                self._side_panel_buffer is None
                or self._side_panel_buffer.get_size() != (WINDOW_WIDTH, WINDOW_HEIGHT)
            ):
                self._side_panel_buffer = pygame.Surface(
                    (WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA
                )
            self._side_panel_buffer.fill((0, 0, 0, 0))
            self._paint_side_panel_contents(self._side_panel_buffer, mouse_pos=mouse_pos)

            sub = self._side_panel_buffer.subsurface(panel_rect)
            if side_alpha < 255:
                sub_copy = sub.copy()
                sub_copy.set_alpha(side_alpha)
                surface.blit(sub_copy, panel_rect.move(slide_dx, 0).topleft)
            else:
                surface.blit(sub, panel_rect.move(slide_dx, 0).topleft)
            return

        self._paint_side_panel_contents(surface, mouse_pos=mouse_pos)

    def _paint_side_panel_contents(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int] | None = None,
    ) -> None:
        """Paints inspector frame, telemetry split-rows, and verdict panel directly onto surface."""
        if self.state is None:
            return
        panel_rect = self.side_panel_rect

        # Floating Obsidian Inspector container (#101218, 1px hairline, corner registration ticks)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_INSPECTOR,
            panel_rect,
            border_radius=CARD_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            panel_rect,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )
        draw_crosshairs(
            surface,
            panel_rect,
            inset=7,
            size=6,
            color=COLOR_GRID_CROSSHAIR,
        )

        font_eyebrow = load_font("mono_bold", 10)
        font_row_lbl = load_font("mono_bold", 10)
        font_row_val = load_font("mono_bold", 11)

        # Top inspector header line: live Acid Lime pip + DOSSIER // INSPECTOR + grid size
        header_cy = panel_rect.y + 17
        pygame.draw.rect(
            surface,
            COLOR_ACCENT_LIME,
            pygame.Rect(panel_rect.x + 12, header_cy - 2, 4, 4),
        )
        title_surf = font_eyebrow.render("DOSSIER // INSPECTOR", True, COLOR_TEXT_SECONDARY)
        surface.blit(
            title_surf,
            title_surf.get_rect(midleft=(panel_rect.x + 21, header_cy)),
        )
        grid_surf = font_eyebrow.render(f"{self.state.n}x{self.state.n}", True, COLOR_TEXT_MUTED)
        surface.blit(
            grid_surf,
            grid_surf.get_rect(midright=(panel_rect.right - 12, header_cy)),
        )

        # PublicState metrics rendered as two-tone split rows (#1A1D25 left | #B8BDC7 silver right)
        total_cells = self.state.n * self.state.n
        proved_cnt = len(self.state.proved)
        unsolved_cnt = len(self.state.unsolved)
        revealed_cnt = len(self.state.revealed)

        telemetry_values = (
            ("SOLVED", f"{proved_cnt:02d} / {total_cells:02d}"),
            ("UNSOLVED", f"{unsolved_cnt:02d}"),
            ("CLUES", f"{revealed_cnt:02d}"),
        )

        for label, value in telemetry_values:
            left_rect, right_rect = self.telemetry_row_rects[label]
            full_row = left_rect.union(right_rect)

            pygame.draw.rect(
                surface,
                COLOR_SURFACE_ELEVATED,
                left_rect,
                border_top_left_radius=CONTROL_CORNER_RADIUS,
                border_bottom_left_radius=CONTROL_CORNER_RADIUS,
            )
            pygame.draw.rect(
                surface,
                COLOR_VALUE_CHIP_BG,
                right_rect,
                border_top_right_radius=CONTROL_CORNER_RADIUS,
                border_bottom_right_radius=CONTROL_CORNER_RADIUS,
            )
            pygame.draw.rect(
                surface,
                COLOR_SURFACE_BORDER,
                full_row,
                width=1,
                border_radius=CONTROL_CORNER_RADIUS,
            )

            lbl_surf = font_row_lbl.render(label, True, COLOR_TEXT_SECONDARY)
            surface.blit(
                lbl_surf,
                lbl_surf.get_rect(midleft=(left_rect.x + 8, left_rect.centery)),
            )
            val_surf = font_row_val.render(value, True, COLOR_INK_DARK)
            surface.blit(val_surf, val_surf.get_rect(center=right_rect.center))

        # Structural 1px divider between telemetry rows and Selected Dossier / VerdictPanel
        divider_y = panel_rect.y + 120
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (panel_rect.x + 12, divider_y),
            (panel_rect.right - 12, divider_y),
            width=1,
        )

        # Render Selected Dossier Inspector, adjacent verdict bar & terminal feedback log
        cursor = mouse_pos if mouse_pos is not None else pygame.mouse.get_pos()
        self.verdict_panel.render(
            surface,
            self.state,
            cursor,
            allow_submit=not self.is_auto_solving,
        )

    def _render_empty_state(self, target: pygame.Surface | None = None) -> None:
        """Draws placeholder when no puzzle is loaded."""
        surface = target if target is not None else self.screen
        msg = self._font_title.render("NO PUZZLE LOADED", True, COLOR_TEXT_MUTED)
        rect = msg.get_rect(center=self.workspace_rect.center)
        surface.blit(msg, rect)

    def _dispatch_menu_action(self, action: MenuAction | None) -> None:
        """Executes an action returned by ``StartMenu.handle_key`` or ``handle_click``."""
        if action == "start":
            self.start_menu.mark_intro_seen()
            if self._puzzle_options:
                self.open_puzzle_selector(animate=True)
            else:
                self.start_game(animate=True)
        elif action == "exit":
            self.start_menu.mark_intro_seen()
            self.is_running = False

    def _dispatch_selector_action(self, action: SelectorAction | None) -> None:
        """Executes an action returned by ``PuzzleSelectorMenu.handle_key`` or ``handle_click``."""
        if action is None or action == "select_option":
            return
        if action == "back":
            self.open_start_menu(animate=True)
        elif action == "deploy":
            option = self.puzzle_selector.selected_option
            if option is not None:
                self.start_game(option, animate=True)
            else:
                self.start_game(animate=True)

    def _dispatch_overlay_action(self, action: str | None) -> None:
        """Executes an action returned by ``ModalOverlay.handle_key`` or ``handle_click``."""
        if action is None or action == "select_option":
            return
        if action in ("cancel", "continue"):
            self.dismiss_overlay()
        elif action == "puzzle_selector":
            self.open_puzzle_selector(animate=True)
        elif action == "main_menu":
            self.open_start_menu(animate=True)
        elif action == "confirm_exit":
            self.dismiss_overlay()
            self.is_running = False
        elif action in ("confirm_restart", "restart"):
            self.restart(animate=True)
        elif action == "load_next":
            self.load_next_puzzle(animate=True)
        elif action == "load_selected":
            option = self.overlay.selected_option
            if option is not None:
                self.select_puzzle_option(option, animate=True)
            else:
                self.dismiss_overlay()

    def _trigger_control_action(self, ctrl_action: str | None) -> None:
        """Executes a top-bar control action (Load, Restart, Hint, Auto Solve)."""
        if ctrl_action is None:
            return
        if self.is_auto_solving and ctrl_action != "auto_solve":
            self.hint_message = f"Auto Solve running: pause before {ctrl_action}."
            return
        if ctrl_action == "load":
            if self._puzzle_options:
                self.open_load_picker()
            else:
                self.load_puzzle(None, animate=True)
        elif ctrl_action == "restart":
            if self._has_progress():
                self.open_confirm_restart()
            else:
                self.restart(animate=True)
        elif ctrl_action == "hint":
            self.request_hint()
        elif ctrl_action == "auto_solve":
            if self.is_auto_solving:
                self.stop_auto_solve()
                self.hint_message = "Auto Solve paused."
            else:
                self.start_auto_solve()

    def handle_key_event(self, key: int, mod: int = 0) -> None:
        """Routes a single keyboard press across menus, overlays, grid nav, and shortcuts."""
        if self.scene_transition.is_active:
            return

        if self.is_in_menu:
            self._dispatch_menu_action(self.start_menu.handle_key(key))
            return

        if self.is_in_selector:
            self._dispatch_selector_action(self.puzzle_selector.handle_key(key))
            return

        if self.overlay.is_open:
            self._dispatch_overlay_action(self.overlay.handle_key(key))
            return

        if key == pygame.K_ESCAPE:
            self.open_pause_menu()
            return

        # Arrow-key and WASD board navigation synced with the animated selection reticle
        # (Bare 'A' stays reserved for AUTO SOLVE [A]; Shift+A moves left cleanly.)
        nav_deltas: dict[int, tuple[int, int]] = {
            pygame.K_UP: (-1, 0),
            pygame.K_DOWN: (1, 0),
            pygame.K_LEFT: (0, -1),
            pygame.K_RIGHT: (0, 1),
            pygame.K_w: (-1, 0),
            pygame.K_s: (1, 0),
            pygame.K_d: (0, 1),
        }
        if key == pygame.K_a and bool(mod & pygame.KMOD_SHIFT):
            self.move_selection(0, -1)
            return
        if key in nav_deltas:
            d_row, d_col = nav_deltas[key]
            self.move_selection(d_row, d_col)
            return

        # 1. Action shortcuts: Load (L), Restart (R), Hint (H), Auto Solve (A / Space)
        ctrl_action = self.controls_bar.handle_key(key)
        if ctrl_action is not None:
            self._trigger_control_action(ctrl_action)
            return

        # 2. Verdict panel shortcuts: Innocent (I), Criminal (C) — locked during Auto Solve
        if not self.is_auto_solving and self.state is not None and self.selected_cell is not None:
            is_unsolved = (
                self.selected_cell in self.state.unsolved
                and self.selected_cell not in dict(self.state.proved)
            )
            action = self.verdict_panel.handle_key(
                key,
                is_unsolved=is_unsolved,
            )
            if action is not None:
                self.submit_verdict(self.selected_cell, action)

    def handle_click_event(self, pos: tuple[int, int]) -> None:
        """Routes a left-mouse click across menus, overlays, toolbar, board, and panel."""
        if self.scene_transition.is_active:
            return

        if self.is_in_menu:
            self._dispatch_menu_action(self.start_menu.handle_click(pos))
            return

        if self.is_in_selector:
            self._dispatch_selector_action(self.puzzle_selector.handle_click(pos))
            return

        if self.overlay.is_open:
            self._dispatch_overlay_action(self.overlay.handle_click(pos))
            return

        # 1. Action toolbar buttons (Load, Restart, Hint, Auto Solve)
        ctrl_action = self.controls_bar.handle_click(pos)
        if ctrl_action is not None:
            self._trigger_control_action(ctrl_action)
            return

        # 2. Click on board cell
        clicked_cell = self.board_renderer.cell_at(pos)
        if clicked_cell is not None:
            self.select_cell(clicked_cell)
            return

        # 3. Click on verdict submission buttons — locked during Auto Solve
        if not self.is_auto_solving and self.state is not None and self.selected_cell is not None:
            is_unsolved = (
                self.selected_cell in self.state.unsolved
                and self.selected_cell not in dict(self.state.proved)
            )
            action = self.verdict_panel.handle_click(
                pos,
                is_unsolved=is_unsolved,
            )
            if action is not None:
                self.submit_verdict(self.selected_cell, action)

    def run(self, max_frames: int | None = None) -> None:
        """Runs the main Pygame event loop.

        Args:
            max_frames: Optional frame limit (useful for testing or automated snapshots).
        """
        self.is_running = True
        frame_count = 0
        frame_dt = 1.0 / FPS

        while self.is_running:
            for event in pygame.event.get():
                if event.type in (AUTO_SOLVE_STEP_EVENT, AUTO_SOLVE_DONE_EVENT):
                    self.handle_auto_solve_event(event)
                elif event.type == pygame.QUIT:
                    self.is_running = False
                elif event.type == pygame.KEYDOWN:
                    self.handle_key_event(event.key, getattr(event, "mod", 0))
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.is_in_menu and not self.scene_transition.is_active:
                        self.start_menu.handle_mouse_down(event.pos)
                    elif self.is_in_selector and not self.scene_transition.is_active:
                        self.puzzle_selector.handle_mouse_down(event.pos)
                    else:
                        self.handle_click_event(event.pos)
                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    if self.is_in_menu and not self.scene_transition.is_active:
                        self._dispatch_menu_action(self.start_menu.handle_mouse_up(event.pos))
                    elif self.is_in_selector and not self.scene_transition.is_active:
                        self._dispatch_selector_action(
                            self.puzzle_selector.handle_mouse_up(event.pos)
                        )

            self.render_frame(dt=frame_dt)
            elapsed_ms = self.clock.tick(FPS)
            frame_dt = min(0.05, max(0.0, elapsed_ms / 1000.0)) if elapsed_ms > 0 else (1.0 / FPS)

            frame_count += 1
            if max_frames is not None and frame_count >= max_frames:
                break

        self.stop_auto_solve()
        pygame.quit()


def launch_gui(
    state: PublicState | None = None,
    engine: Any | None = None,
    agent: Any | None = None,
    puzzles: Sequence[PuzzleOption] | None = None,
    active_puzzle_id: str | None = None,
    on_select_puzzle: Callable[[PuzzleOption], None] | None = None,
    show_start_menu: bool = True,
    transition_config: TransitionConfig | None = None,
    step_delay_s: float = 0.0,
) -> None:
    """Helper entry point to launch the GUI."""
    app = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=puzzles,
        active_puzzle_id=active_puzzle_id,
        on_select_puzzle=on_select_puzzle,
        show_start_menu=show_start_menu,
        transition_config=transition_config,
        step_delay_s=step_delay_s,
    )
    app.run()


if __name__ == "__main__":
    launch_gui()
    sys.exit(0)
