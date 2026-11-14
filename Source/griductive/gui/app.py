"""Main GUI application shell for Griductive Solver."""

from __future__ import annotations

import sys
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
    ) -> None:
        """Initialises Pygame window, board renderer and verdict panel.

        Args:
            state: Initial PublicState to render.
            engine: Optional game engine instance providing coarse API (Boundary 4).
        """
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption(WINDOW_TITLE)
        self.clock = pygame.time.Clock()
        self.is_running = False

        self.engine: Any = engine
        if state is not None:
            self.state: PublicState | None = state
        elif engine is not None and hasattr(engine, "public_state"):
            self.state = engine.public_state()
        else:
            self.state = None

        self.board_renderer = BoardRenderer(pygame.Rect(60, 90, 720, 620))
        self.verdict_panel = VerdictPanel(pygame.Rect(800, 185, 260, 480))
        self.selected_cell: Cell | None = None
        self.selected_clue: Clue | None = None
        self.highlight_cells: set[str] = set()

        # Fonts for HUD & Title
        self._font_title = pygame.font.SysFont("dejavusans,arial,helvetica", 22, bold=True)
        self._font_subtitle = pygame.font.SysFont("dejavusans,arial,helvetica", 12)
        self._font_stats = pygame.font.SysFont("dejavusans,arial,helvetica", 13, bold=True)

    def set_state(self, state: PublicState) -> None:
        """Updates the displayed PublicState."""
        self.state = state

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

    def render_frame(self) -> None:
        """Draws a single frame to the screen surface."""
        self.screen.fill(COLOR_BG)

        # 1. Header Banner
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
        """Draws top title bar and course metadata."""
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
                    elif self.state is not None and self.selected_cell is not None:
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
                    clicked_cell = self.board_renderer.cell_at(event.pos)
                    if clicked_cell is not None:
                        self.select_cell(clicked_cell)
                    elif self.state is not None and self.selected_cell is not None:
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
) -> None:
    """Helper entry point to launch the GUI."""
    app = GriductiveApp(state=state, engine=engine)
    app.run()


if __name__ == "__main__":
    launch_gui()
    sys.exit(0)
