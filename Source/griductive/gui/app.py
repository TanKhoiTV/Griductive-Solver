"""Main GUI application shell for Griductive Solver."""

from __future__ import annotations

import sys
import threading
from typing import Any

import pygame

from griductive.core.contracts import (
    Cell,
    Clue,
    DeductionStep,
    PublicState,
    Status,
    VerdictResult,
)
from griductive.gui.board import BoardRenderer
from griductive.gui.controls import ControlsBar
from griductive.gui.theme import (
    COLOR_BG,
    COLOR_SURFACE,
    COLOR_SURFACE_BORDER,
    COLOR_TEXT_ACCENT,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    FPS,
    WINDOW_HEIGHT,
    WINDOW_TITLE,
    WINDOW_WIDTH,
)
from griductive.gui.verdict_panel import VerdictPanel


class GriductiveApp:
    """Pygame application displaying the Griductive game board and controls."""

    def __init__(
        self,
        state: PublicState | None = None,
        engine: Any | None = None,
        agent: Any | None = None,
    ) -> None:
        """Initialises Pygame window, board renderer, verdict panel, and controls.

        Args:
            state: Initial PublicState to render.
            engine: Optional game engine instance providing coarse API (Boundary 4).
            agent: Optional deductive logic agent providing hint and solve API (Boundary 4).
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

        self.board_renderer = BoardRenderer(pygame.Rect(60, 90, 720, 620))
        self.verdict_panel = VerdictPanel(pygame.Rect(800, 185, 260, 480))
        self.controls_bar = ControlsBar(pygame.Rect(0, 0, WINDOW_WIDTH, 70))

        self.selected_cell: Cell | None = None
        self.selected_clue: Clue | None = None
        self.highlight_cells: set[str] = set()

        self.hint_message: str | None = None
        self.is_auto_solving: bool = False

        # Fonts for HUD & Title
        self._font_title = pygame.font.SysFont("dejavusans,arial,helvetica", 22, bold=True)
        self._font_subtitle = pygame.font.SysFont("dejavusans,arial,helvetica", 12)
        self._font_stats = pygame.font.SysFont("dejavusans,arial,helvetica", 13, bold=True)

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
        if self.engine is None or not hasattr(self.engine, "submit_verdict"):
            return None

        previously_revealed = (
            {rc.cell for rc in self.state.revealed} if self.state is not None else set()
        )

        result: VerdictResult = self.engine.submit_verdict(cell, status)
        if hasattr(self.engine, "public_state"):
            self.state = self.engine.public_state()

        # Trigger card flip animation for newly revealed cards
        if self.state is not None:
            newly_revealed = {rc.cell for rc in self.state.revealed} - previously_revealed
            for flipped_cell in newly_revealed:
                self.board_renderer.trigger_card_flip(flipped_cell)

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
        self.state = new_state

        newly_revealed = {rc.cell for rc in new_state.revealed} - previously_revealed
        for flipped_cell in newly_revealed:
            self.board_renderer.trigger_card_flip(flipped_cell)

        if step.verdict is not None:
            cell, _ = step.verdict
            self.select_cell(cell)

    def load_puzzle(self, puzzle_source: Any = None) -> None:
        """Loads a puzzle and resets game state (§4.1, Issue #50).

        Args:
            puzzle_source: PublicState instance, puzzle dictionary, file path, or None.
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

        self.select_cell(None)
        self.highlight_cells.clear()
        self.verdict_panel.set_selected_cell(None)
        self.verdict_panel.set_feedback(None)
        self.board_renderer.finish_animations()
        self.hint_message = "Puzzle loaded successfully."

    def restart(self) -> None:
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

        self.select_cell(None)
        self.highlight_cells.clear()
        self.verdict_panel.set_selected_cell(None)
        self.verdict_panel.set_feedback(None)
        self.board_renderer.finish_animations()
        self.hint_message = "Board restarted to initial state."

    def request_hint(self) -> Any:
        """Surfaces a forced character and/or relevant clue from the logic agent (§4.1, §4.4).

        Queries the agent's hint() API without altering game state, selecting and highlighting
        the forced character on the board.
        """
        if self.state is None:
            self.hint_message = "HINT: No puzzle loaded."
            return None

        hint_provider = self.agent or self.engine
        if hint_provider is None or not hasattr(hint_provider, "hint"):
            self.hint_message = "HINT: No logic agent attached."
            return None

        hint_result = hint_provider.hint(self.state) if self.agent else hint_provider.hint()

        cell: Cell | None = None
        status: Status | None = None
        outcome = "FORCED"

        if isinstance(hint_result, tuple):
            if len(hint_result) >= 2:
                cell, status = hint_result[0], hint_result[1]
        elif hasattr(hint_result, "outcome"):
            outcome = getattr(hint_result, "outcome")
            cell = getattr(hint_result, "cell", None)
            status = getattr(hint_result, "status", None)
        elif hasattr(hint_result, "forced_cell"):
            cell = getattr(hint_result, "forced_cell", None)
            status = getattr(hint_result, "status", None)
        elif isinstance(hint_result, dict):
            outcome = hint_result.get("outcome", "FORCED")
            cell = hint_result.get("cell") or hint_result.get("forced_cell")
            status = hint_result.get("status")

        if outcome == "FORCED" and cell is not None:
            self.select_cell(cell)
            self.highlight_cells = {cell}
            st_text = f" as {status.upper()}" if status else ""
            self.hint_message = f"HINT: Cell {cell} is logically forced{st_text}!"
        elif outcome == "SOLVED":
            self.hint_message = "HINT: Puzzle is already fully solved."
        elif outcome == "UNKNOWN":
            self.hint_message = "HINT: No forced moves available (deduction stalled)."
        elif outcome == "INCONSISTENT":
            self.hint_message = "HINT: Inconsistency detected in current state."
        else:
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
        if solver is None or not hasattr(solver, "step"):
            self.is_auto_solving = False
            return False

        step_res = solver.step(self.state) if self.agent else solver.step()
        if step_res is None:
            self.is_auto_solving = False
            self.hint_message = "Auto Solve finished: no further moves."
            return False

        step, new_state = step_res
        self.on_auto_solve_step(step, new_state)

        if len(new_state.unsolved) == 0:
            self.is_auto_solving = False
            self.hint_message = "Auto Solve complete! All cards solved."
        else:
            self.hint_message = f"Auto Solve step {step.step} proved {step.verdict}."
        return True

    def start_auto_solve(self) -> None:
        """Starts Auto Solve driven by per-step callbacks (ADR-009, Boundary 4)."""
        if self.state is None or len(self.state.unsolved) == 0:
            self.hint_message = "Puzzle already solved."
            return

        self.is_auto_solving = True
        self.hint_message = "Auto Solve running..."

        solver = self.agent or self.engine
        if solver is not None and hasattr(solver, "solve"):
            def _worker() -> None:
                def _callback(step: DeductionStep, new_state: PublicState) -> None:
                    if not self.is_auto_solving:
                        return
                    self.on_auto_solve_step(step, new_state)

                try:
                    solver.solve(self.state, on_step=_callback)
                finally:
                    self.is_auto_solving = False
                    if self.state and len(self.state.unsolved) == 0:
                        self.hint_message = "Auto Solve complete! All cards solved."

            thread = threading.Thread(target=_worker, daemon=True)
            thread.start()
        elif solver is not None and hasattr(solver, "step"):
            self.step_auto_solve()

    def stop_auto_solve(self) -> None:
        """Cancels or pauses any running Auto Solve process."""
        self.is_auto_solving = False

    def render_frame(self) -> None:
        """Draws a single frame to the screen surface."""
        self.screen.fill(COLOR_BG)

        # 1. Header Banner & Toolbar
        self._render_header()

        # 2. Main Board Grid
        if self.state is not None:
            self.board_renderer.render(
                self.screen,
                self.state,
                highlight_cells=self.highlight_cells,
                selected_cell=self.selected_cell,
            )
            self._render_side_panel()
        else:
            self._render_empty_state()

        pygame.display.flip()

    def _render_header(self) -> None:
        """Draws top title bar, course metadata, and action controls toolbar."""
        header_rect = pygame.Rect(0, 0, WINDOW_WIDTH, 70)
        pygame.draw.rect(self.screen, COLOR_SURFACE, header_rect)
        pygame.draw.line(
            self.screen,
            COLOR_SURFACE_BORDER,
            (0, 70),
            (WINDOW_WIDTH, 70),
            width=1,
        )

        title_surf = self._font_title.render("GRIDUCTIVE SOLVER", True, COLOR_TEXT_PRIMARY)
        self.screen.blit(title_surf, (60, 14))

        sub_surf = self._font_subtitle.render(
            "CSC14003 Project 2 · Hand-Written DPLL & Deductive Logic Agent · Role B GUI",
            True,
            COLOR_TEXT_MUTED,
        )
        self.screen.blit(sub_surf, (60, 44))

        # Four Controls Action Toolbar (§4.1, Issue #50)
        mouse_pos = pygame.mouse.get_pos()
        self.controls_bar.render(
            self.screen,
            mouse_pos=mouse_pos,
            is_solving=self.is_auto_solving,
            status_message=self.hint_message,
        )

    def _render_side_panel(self) -> None:
        """Draws right-hand informational status telemetry and verdict panel."""
        assert self.state is not None
        panel_rect = pygame.Rect(800, 90, 260, 620)
        pygame.draw.rect(self.screen, COLOR_SURFACE, panel_rect, border_radius=8)
        pygame.draw.rect(self.screen, COLOR_SURFACE_BORDER, panel_rect, width=1, border_radius=8)

        # Telemetry title
        panel_title = self._font_stats.render("GAME TELEMETRY", True, COLOR_TEXT_ACCENT)
        self.screen.blit(panel_title, (panel_rect.x + 14, panel_rect.y + 12))

        # Metrics from PublicState
        total_cells = self.state.n * self.state.n
        proved_cnt = len(self.state.proved)
        unsolved_cnt = len(self.state.unsolved)
        revealed_cnt = len(self.state.revealed)

        m1_lbl = self._font_subtitle.render("Grid:", True, COLOR_TEXT_MUTED)
        m1_val = self._font_stats.render(f"{self.state.n}x{self.state.n}", True, COLOR_TEXT_PRIMARY)
        self.screen.blit(m1_lbl, (panel_rect.x + 14, panel_rect.y + 36))
        self.screen.blit(m1_val, (panel_rect.x + 52, panel_rect.y + 34))

        m2_lbl = self._font_subtitle.render("Proved:", True, COLOR_TEXT_MUTED)
        m2_val = self._font_stats.render(f"{proved_cnt}/{total_cells}", True, COLOR_TEXT_PRIMARY)
        self.screen.blit(m2_lbl, (panel_rect.x + 126, panel_rect.y + 36))
        self.screen.blit(m2_val, (panel_rect.x + 184, panel_rect.y + 34))

        m3_lbl = self._font_subtitle.render("Clues:", True, COLOR_TEXT_MUTED)
        m3_val = self._font_stats.render(str(revealed_cnt), True, COLOR_TEXT_PRIMARY)
        self.screen.blit(m3_lbl, (panel_rect.x + 14, panel_rect.y + 60))
        self.screen.blit(m3_val, (panel_rect.x + 60, panel_rect.y + 58))

        m4_lbl = self._font_subtitle.render("Unsolved:", True, COLOR_TEXT_MUTED)
        m4_val = self._font_stats.render(str(unsolved_cnt), True, COLOR_TEXT_PRIMARY)
        self.screen.blit(m4_lbl, (panel_rect.x + 126, panel_rect.y + 60))
        self.screen.blit(m4_val, (panel_rect.x + 196, panel_rect.y + 58))

        # Divider line
        pygame.draw.line(
            self.screen,
            COLOR_SURFACE_BORDER,
            (panel_rect.x + 10, panel_rect.y + 88),
            (panel_rect.right - 10, panel_rect.y + 88),
            width=1,
        )

        # Render verdict submission controls & refusal feedback
        mouse_pos = pygame.mouse.get_pos()
        self.verdict_panel.render(self.screen, self.state, mouse_pos)

        # Footer hint
        hint_rect = pygame.Rect(
            panel_rect.x + 10,
            panel_rect.bottom - 44,
            panel_rect.width - 20,
            34,
        )
        pygame.draw.rect(self.screen, COLOR_BG, hint_rect, border_radius=4)
        hint_surf = self._font_subtitle.render(
            "B4: Coarse Engine Calls Only",
            True,
            COLOR_TEXT_MUTED,
        )
        hint_txt_rect = hint_surf.get_rect(center=hint_rect.center)
        self.screen.blit(hint_surf, hint_txt_rect)

    def _render_empty_state(self) -> None:
        """Draws placeholder when no puzzle is loaded."""
        center_x = WINDOW_WIDTH // 2
        center_y = WINDOW_HEIGHT // 2
        msg = self._font_title.render("No Puzzle Loaded", True, COLOR_TEXT_MUTED)
        rect = msg.get_rect(center=(center_x, center_y))
        self.screen.blit(msg, rect)

    def run(self, max_frames: int | None = None) -> None:
        """Runs the main Pygame event loop.

        Args:
            max_frames: Optional frame limit (useful for testing or automated snapshots).
        """
        self.is_running = True
        frame_count = 0

        while self.is_running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.is_running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.is_running = False
                    else:
                        # 1. Action shortcuts: Load (L), Restart (R), Hint (H), Auto Solve (A)
                        ctrl_action = self.controls_bar.handle_key(event.key)
                        if ctrl_action == "load":
                            self.load_puzzle(None)
                        elif ctrl_action == "restart":
                            self.restart()
                        elif ctrl_action == "hint":
                            self.request_hint()
                        elif ctrl_action == "auto_solve":
                            self.start_auto_solve()
                        elif self.state is not None and self.selected_cell is not None:
                            # 2. Verdict panel shortcuts: Innocent (I), Criminal (C)
                            is_unsolved = (
                                self.selected_cell in self.state.unsolved
                                and self.selected_cell not in dict(self.state.proved)
                            )
                            action = self.verdict_panel.handle_key(
                                event.key,
                                is_unsolved=is_unsolved,
                            )
                            if action is not None:
                                self.submit_verdict(self.selected_cell, action)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    # 1. Action toolbar buttons (Load, Restart, Hint, Auto Solve)
                    ctrl_action = self.controls_bar.handle_click(event.pos)
                    if ctrl_action == "load":
                        self.load_puzzle(None)
                    elif ctrl_action == "restart":
                        self.restart()
                    elif ctrl_action == "hint":
                        self.request_hint()
                    elif ctrl_action == "auto_solve":
                        self.start_auto_solve()
                    else:
                        # 2. Click on board cell
                        clicked_cell = self.board_renderer.cell_at(event.pos)
                        if clicked_cell is not None:
                            self.select_cell(clicked_cell)
                        elif self.state is not None and self.selected_cell is not None:
                            # 3. Click on verdict submission buttons
                            is_unsolved = (
                                self.selected_cell in self.state.unsolved
                                and self.selected_cell not in dict(self.state.proved)
                            )
                            action = self.verdict_panel.handle_click(
                                event.pos,
                                is_unsolved=is_unsolved,
                            )
                            if action is not None:
                                self.submit_verdict(self.selected_cell, action)

            self.render_frame()
            self.clock.tick(FPS)

            frame_count += 1
            if max_frames is not None and frame_count >= max_frames:
                break

        pygame.quit()


def launch_gui(
    state: PublicState | None = None,
    engine: Any | None = None,
    agent: Any | None = None,
) -> None:
    """Helper entry point to launch the GUI."""
    app = GriductiveApp(state=state, engine=engine, agent=agent)
    app.run()


if __name__ == "__main__":
    launch_gui()
    sys.exit(0)
