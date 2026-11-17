"""Main GUI application shell for Griductive Solver."""

from __future__ import annotations

import sys

import pygame

from griductive.core.contracts import PublicState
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


class GriductiveApp:
    """Pygame application displaying the Griductive game board and controls."""

    def __init__(self, state: PublicState | None = None) -> None:
        """Initialises Pygame window and renderer.

        Args:
            state: Initial PublicState to render.
        """
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption(WINDOW_TITLE)
        self.clock = pygame.time.Clock()
        self.is_running = False

        self.state: PublicState | None = state
        self.board_renderer = BoardRenderer(pygame.Rect(60, 90, 720, 620))
        self.highlight_cells: set[str] = set()

        # Fonts for HUD & Title
        self._font_title = pygame.font.SysFont("dejavusans,arial,helvetica", 22, bold=True)
        self._font_subtitle = pygame.font.SysFont("dejavusans,arial,helvetica", 12)
        self._font_stats = pygame.font.SysFont("dejavusans,arial,helvetica", 13, bold=True)

    def set_state(self, state: PublicState) -> None:
        """Updates the displayed PublicState."""
        self.state = state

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
        """Draws right-hand informational status telemetry."""
        assert self.state is not None
        panel_rect = pygame.Rect(800, 90, 260, 620)
        pygame.draw.rect(self.screen, COLOR_SURFACE, panel_rect, border_radius=8)
        pygame.draw.rect(self.screen, COLOR_SURFACE_BORDER, panel_rect, width=1, border_radius=8)

        # Telemetry title
        panel_title = self._font_stats.render("GAME TELEMETRY", True, COLOR_TEXT_ACCENT)
        self.screen.blit(panel_title, (panel_rect.x + 16, panel_rect.y + 16))

        # Metrics from PublicState
        total_cells = self.state.n * self.state.n
        proved_cnt = len(self.state.proved)
        revealed_cnt = len(self.state.revealed)
        unsolved_cnt = len(self.state.unsolved)

        metrics = [
            ("Grid Dimension", f"{self.state.n} x {self.state.n}"),
            ("Total Cells", str(total_cells)),
            ("Proved Statuses", f"{proved_cnt} / {total_cells}"),
            ("Revealed Clues", str(revealed_cnt)),
            ("Unsolved Cards", str(unsolved_cnt)),
        ]

        y_offset = panel_rect.y + 50
        for label, val in metrics:
            lbl_surf = self._font_subtitle.render(label, True, COLOR_TEXT_MUTED)
            val_surf = self._font_stats.render(val, True, COLOR_TEXT_PRIMARY)
            self.screen.blit(lbl_surf, (panel_rect.x + 16, y_offset))
            self.screen.blit(val_surf, (panel_rect.x + 16, y_offset + 18))
            y_offset += 46

        # Hint / Instructions
        hint_y = panel_rect.bottom - 90
        info_rect = pygame.Rect(panel_rect.x + 12, hint_y, panel_rect.width - 24, 76)
        pygame.draw.rect(self.screen, COLOR_BG, info_rect, border_radius=6)
        msg_1 = self._font_subtitle.render("Rendered from PublicState", True, COLOR_TEXT_ACCENT)
        msg_2 = self._font_subtitle.render("Hidden solution sealed (B1)", True, COLOR_TEXT_MUTED)
        self.screen.blit(msg_1, (info_rect.x + 10, info_rect.y + 14))
        self.screen.blit(msg_2, (info_rect.x + 10, info_rect.y + 36))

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
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.is_running = False

            self.render_frame()
            self.clock.tick(FPS)

            frame_count += 1
            if max_frames is not None and frame_count >= max_frames:
                break

        pygame.quit()


def launch_gui(state: PublicState | None = None) -> None:
    """Helper entry point to launch the GUI."""
    app = GriductiveApp(state=state)
    app.run()


if __name__ == "__main__":
    launch_gui()
    sys.exit(0)
