"""The four game controls: Load, Restart, Hint and Auto Solve (§4.1, Issue #50, Boundary 4).

Renders and handles the top action bar buttons and keyboard shortcuts.
"""

from __future__ import annotations

import pygame

from griductive.gui.theme import (
    COLOR_BTN_CONTROL,
    COLOR_BTN_CONTROL_ACTIVE,
    COLOR_BTN_CONTROL_BORDER,
    COLOR_BTN_CONTROL_HOVER,
    COLOR_BTN_TEXT,
    COLOR_TEXT_ACCENT,
    COLOR_TEXT_MUTED,
)


class ControlsBar:
    """Action bar rendering and handling Load, Restart, Hint and Auto Solve buttons."""

    def __init__(self, bounds: pygame.Rect) -> None:
        """Initialises controls bar layout and button rectangles.

        Args:
            bounds: Bounding rectangle in the header / action toolbar region.
        """
        self.bounds = bounds

        # Allocate 4 action buttons
        btn_spacing = 10
        btn_height = 36
        btn_y = bounds.y + (bounds.height - btn_height) // 2

        # 4 buttons: Load (90px), Restart (100px), Hint (90px), Auto Solve (130px)
        w_load = 90
        w_restart = 100
        w_hint = 90
        w_solve = 130

        x_start = bounds.right - (w_load + w_restart + w_hint + w_solve + 3 * btn_spacing) - 20

        self.btn_load_rect = pygame.Rect(x_start, btn_y, w_load, btn_height)
        self.btn_restart_rect = pygame.Rect(
            self.btn_load_rect.right + btn_spacing,
            btn_y,
            w_restart,
            btn_height,
        )
        self.btn_hint_rect = pygame.Rect(
            self.btn_restart_rect.right + btn_spacing,
            btn_y,
            w_hint,
            btn_height,
        )
        self.btn_autosolve_rect = pygame.Rect(
            self.btn_hint_rect.right + btn_spacing,
            btn_y,
            w_solve,
            btn_height,
        )

        self._font_btn: pygame.font.Font | None = None
        self._font_hint: pygame.font.Font | None = None

    def _init_fonts(self) -> None:
        """Initialises typography for controls."""
        if self._font_btn is not None:
            return
        if not pygame.font.get_init():
            pygame.font.init()
        self._font_btn = pygame.font.SysFont("dejavusans,arial,helvetica", 12, bold=True)
        self._font_hint = pygame.font.SysFont("dejavusans,arial,helvetica", 11)

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        """Processes mouse clicks on action buttons.

        Args:
            pos: Mouse position (x, y).

        Returns:
            One of 'load', 'restart', 'hint', 'auto_solve', or None if no button clicked.
        """
        if self.btn_load_rect.collidepoint(pos):
            return "load"
        if self.btn_restart_rect.collidepoint(pos):
            return "restart"
        if self.btn_hint_rect.collidepoint(pos):
            return "hint"
        if self.btn_autosolve_rect.collidepoint(pos):
            return "auto_solve"
        return None

    def handle_key(self, key: int) -> str | None:
        """Processes keyboard shortcuts for the four controls.

        - L: Load
        - R: Restart
        - H: Hint
        - A or Space: Auto Solve

        Args:
            key: Pygame key constant.

        Returns:
            Action name string or None if unhandled.
        """
        if key in (pygame.K_l, ord("l"), ord("L")):
            return "load"
        if key in (pygame.K_r, ord("r"), ord("R")):
            return "restart"
        if key in (pygame.K_h, ord("h"), ord("H")):
            return "hint"
        if key in (pygame.K_a, ord("a"), ord("A"), pygame.K_SPACE):
            return "auto_solve"
        return None

    def render(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
        is_solving: bool = False,
        status_message: str | None = None,
    ) -> None:
        """Renders the action toolbar onto the target surface.

        Args:
            surface: Pygame destination surface.
            mouse_pos: Current cursor position for hover states.
            is_solving: True if Auto Solve is currently running.
            status_message: Optional status or hint notification to display.
        """
        self._init_fonts()
        assert self._font_btn is not None
        assert self._font_hint is not None

        buttons = [
            (self.btn_load_rect, "LOAD (L)", False),
            (self.btn_restart_rect, "RESTART (R)", False),
            (self.btn_hint_rect, "HINT (H)", False),
            (
                self.btn_autosolve_rect,
                "SOLVING..." if is_solving else "AUTO SOLVE (A)",
                is_solving,
            ),
        ]

        for rect, label, is_active in buttons:
            is_hover = rect.collidepoint(mouse_pos)
            if is_active:
                bg = COLOR_BTN_CONTROL_ACTIVE
            elif is_hover:
                bg = COLOR_BTN_CONTROL_HOVER
            else:
                bg = COLOR_BTN_CONTROL

            pygame.draw.rect(surface, bg, rect, border_radius=6)
            pygame.draw.rect(surface, COLOR_BTN_CONTROL_BORDER, rect, width=1, border_radius=6)

            text_color = COLOR_TEXT_ACCENT if is_active else COLOR_BTN_TEXT
            lbl_surf = self._font_btn.render(label, True, text_color)
            lbl_rect = lbl_surf.get_rect(center=rect.center)
            surface.blit(lbl_surf, lbl_rect)

        # Optional status banner (e.g., hint message or auto solve progress)
        if status_message:
            msg_surf = self._font_hint.render(status_message, True, COLOR_TEXT_MUTED)
            surface.blit(msg_surf, (self.bounds.x + 60, self.bounds.bottom - 18))
