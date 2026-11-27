"""Top HUD header, identity cluster, four controls, and telemetry ticker (§4.1, DESIGN.md §5.1).

Renders and handles Load [L], Restart [R], Hint [H], and Auto Solve [A] controls
in the Graphic Realism / Tactical Deduction Terminal visual language.
"""

from __future__ import annotations

import pygame

from griductive.gui.fx import (
    AUTO_SOLVE_TICK_S,
    HOVER_DURATION_S,
    ease_out_cubic,
    lerp_color,
    quantized_step,
    step_towards,
)
from griductive.gui.primitives import draw_keycap, draw_pixel_loader
from griductive.gui.theme import (
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_CYAN_BG,
    COLOR_ACCENT_LIME,
    COLOR_ACCENT_LIME_HOVER,
    COLOR_BG,
    COLOR_BTN_CONTROL,
    COLOR_BTN_CONTROL_BORDER,
    COLOR_BTN_CONTROL_HOVER,
    COLOR_BTN_DISABLED,
    COLOR_BTN_DISABLED_BORDER,
    COLOR_BTN_DISABLED_TEXT,
    COLOR_HEADER_BG,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_SURFACE,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_ELEVATED,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    CONTROL_CORNER_RADIUS,
    FPS,
    HEADER_TICKER_HEIGHT,
    ColorRGB,
    load_font,
)


class ControlsBar:
    """Top obsidian HUD header and action toolbar for Load, Restart, Hint, and Auto Solve."""

    def __init__(self, bounds: pygame.Rect) -> None:
        """Initialises header regions and right-aligned action button rectangles.

        Args:
            bounds: Bounding rectangle for the full top header bar (default height 74px).
        """
        self.bounds = bounds

        ticker_h = min(HEADER_TICKER_HEIGHT, max(0, bounds.height - 36))
        main_h = bounds.height - ticker_h

        self.main_bar_rect = pygame.Rect(bounds.x, bounds.y, bounds.width, main_h)
        self.ticker_rect = pygame.Rect(
            bounds.x,
            bounds.y + main_h,
            bounds.width,
            ticker_h,
        )

        # Action controls (34px height, 8px spacing, 2px corner radius)
        btn_spacing = 8
        btn_height = min(34, max(24, main_h - 8))
        btn_y = self.main_bar_rect.y + (self.main_bar_rect.height - btn_height) // 2

        w_load = 94
        w_restart = 116
        w_hint = 92
        w_solve = 152

        total_w = w_load + w_restart + w_hint + w_solve + 3 * btn_spacing
        x_start = bounds.right - total_w - 28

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

        # Deterministic 120 ms pixel-matrix step clock & 70 ms hover blend state (DESIGN.md §6)
        self._loader_elapsed: float = 0.0
        self._loader_phase: int = 0
        self._loader_driven: bool = False
        self._hover_progress: dict[str, float] = {
            "load": 0.0,
            "restart": 0.0,
            "hint": 0.0,
            "auto_solve": 0.0,
        }
        self._hover_driven: bool = False

    @property
    def loader_phase(self) -> int:
        """Current quantized 120 ms step phase of the Auto Solve pixel-matrix loader."""
        return self._loader_phase

    def hover_progress(self, key: str) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for a control button key."""
        return self._hover_progress.get(key, 0.0)

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
        is_solving: bool = False,
    ) -> None:
        """Deterministically advances the 120 ms pixel loader and 70 ms button hover transitions."""
        elapsed = max(0.0, float(dt))

        # 1. Quantized 120 ms pixel-matrix heartbeat clock while Auto Solve is active
        self._loader_driven = True
        if is_solving:
            self._loader_elapsed += elapsed
            self._loader_phase = int(self._loader_elapsed // AUTO_SOLVE_TICK_S)
        else:
            self._loader_elapsed = 0.0
            self._loader_phase = 0

        # 2. Crisp 70 ms hover transitions
        if mouse_pos is not None:
            self._hover_driven = True
            hover_step = elapsed / HOVER_DURATION_S if HOVER_DURATION_S > 0 else 1.0
            targets = {
                "load": (
                    1.0 if (not is_solving and self.btn_load_rect.collidepoint(mouse_pos)) else 0.0
                ),
                "restart": (
                    1.0
                    if (not is_solving and self.btn_restart_rect.collidepoint(mouse_pos))
                    else 0.0
                ),
                "hint": (
                    1.0 if (not is_solving and self.btn_hint_rect.collidepoint(mouse_pos)) else 0.0
                ),
                "auto_solve": 1.0 if self.btn_autosolve_rect.collidepoint(mouse_pos) else 0.0,
            }
            for key, target in targets.items():
                self._hover_progress[key] = step_towards(
                    self._hover_progress[key],
                    target,
                    hover_step,
                )

    def finish_animations(self) -> None:
        """Immediately resets loader clock and button hover transition states."""
        self._loader_elapsed = 0.0
        self._loader_phase = 0
        self._loader_driven = False
        for key in self._hover_progress:
            self._hover_progress[key] = 0.0
        self._hover_driven = False

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        """Processes mouse clicks on action buttons.

        Args:
            pos: Mouse position ``(x, y)``.

        Returns:
            One of ``'load'``, ``'restart'``, ``'hint'``, ``'auto_solve'``, or ``None``.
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

        - ``L``: Load
        - ``R``: Restart
        - ``H``: Hint
        - ``A`` or ``Space``: Auto Solve

        Args:
            key: Pygame key constant.

        Returns:
            Action name string or ``None`` if unhandled.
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
        board_meta: str | None = None,
        loader_phase: int | None = None,
    ) -> None:
        """Renders the full 74px obsidian header, controls, and 22px ticker strip.

        Args:
            surface: Pygame destination surface.
            mouse_pos: Current cursor position for hover states.
            is_solving: True if Auto Solve is currently running.
            status_message: Optional status or hint notification for the ticker strip.
            board_meta: Optional compact board/KB metadata string (e.g. ``"3x3 GRID // KB 01/09"``).
            loader_phase: Optional deterministic step phase for the Auto Solve pixel loader.
        """
        # 1. Top obsidian header backdrop
        pygame.draw.rect(surface, COLOR_HEADER_BG, self.main_bar_rect)

        # 2. Left identity cluster: GRIDUCTIVE // SOLVER + live pip + metadata pill
        self._render_identity_cluster(surface, board_meta=board_meta, is_solving=is_solving)

        # 3. Right action controls (70 ms hover transition when driven, instant snap otherwise)
        def _hover_t(key: str, rect: pygame.Rect) -> float:
            if self._hover_driven:
                return ease_out_cubic(self._hover_progress[key])
            return 1.0 if rect.collidepoint(mouse_pos) else 0.0

        self._render_neutral_button(
            surface,
            self.btn_load_rect,
            label="LOAD",
            key_label="L",
            hover_t=0.0 if is_solving else _hover_t("load", self.btn_load_rect),
            disabled=is_solving,
        )
        self._render_neutral_button(
            surface,
            self.btn_restart_rect,
            label="RESTART",
            key_label="R",
            hover_t=0.0 if is_solving else _hover_t("restart", self.btn_restart_rect),
            disabled=is_solving,
        )
        self._render_hint_button(
            surface,
            self.btn_hint_rect,
            hover_t=0.0 if is_solving else _hover_t("hint", self.btn_hint_rect),
            disabled=is_solving,
        )

        if loader_phase is not None:
            phase = loader_phase
        elif self._loader_driven:
            phase = self._loader_phase
        else:
            phase = pygame.time.get_ticks() // int(AUTO_SOLVE_TICK_S * 1000)

        self._render_autosolve_button(
            surface,
            self.btn_autosolve_rect,
            hover_t=_hover_t("auto_solve", self.btn_autosolve_rect),
            is_solving=is_solving,
            loader_phase=phase,
        )

        # 4. Lower 22px monochrome telemetry / hint ticker strip
        if self.ticker_rect.height > 0:
            self._render_ticker(
                surface,
                status_message=status_message,
                is_solving=is_solving,
            )

        # Bottom 1px structural hairline separating header from workspace
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (self.bounds.left, self.bounds.bottom - 1),
            (self.bounds.right, self.bounds.bottom - 1),
            width=1,
        )

    def _render_identity_cluster(
        self,
        surface: pygame.Surface,
        board_meta: str | None,
        is_solving: bool,
    ) -> None:
        """Draws the left wordmark, Acid Lime status pip, and board/KB metadata pill."""
        cy = self.main_bar_rect.centery
        x = self.main_bar_rect.x + 28

        font_wordmark = load_font("wordmark", 26)
        font_slash = load_font("mono_medium", 13)
        font_meta = load_font("mono_medium", 11)

        word_surf = font_wordmark.render("GRIDUCTIVE", True, COLOR_TEXT_PRIMARY)
        word_rect = word_surf.get_rect(midleft=(x, cy))
        surface.blit(word_surf, word_rect)

        slash_surf = font_slash.render("// SOLVER", True, COLOR_TEXT_MUTED)
        slash_rect = slash_surf.get_rect(midleft=(word_rect.right + 8, cy + 2))
        surface.blit(slash_surf, slash_rect)

        # Live 6x6 Acid Lime status pip
        pip_x = slash_rect.right + 16
        pip_rect = pygame.Rect(pip_x, cy - 3, 6, 6)
        pip_color = COLOR_ACCENT_LIME_HOVER if is_solving else COLOR_ACCENT_LIME
        pygame.draw.rect(surface, pip_color, pip_rect)

        # Compact monospace board/KB metadata pill
        meta_text = board_meta if board_meta else "STANDBY // NO PUZZLE"
        meta_surf = font_meta.render(meta_text, True, COLOR_TEXT_SECONDARY)
        pill_w = meta_surf.get_width() + 14
        pill_h = 20
        pill_rect = pygame.Rect(pip_rect.right + 8, cy - pill_h // 2, pill_w, pill_h)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_ELEVATED,
            pill_rect,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            pill_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        surface.blit(meta_surf, meta_surf.get_rect(center=pill_rect.center))

    def _render_labeled_keycap_content(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        key_label: str,
        text_color: ColorRGB,
        key_bg: ColorRGB,
        key_fg: ColorRGB,
        key_border: ColorRGB | None = None,
    ) -> None:
        """Centers an uppercase UI Sans label alongside an inverted keycap badge inside ``rect``."""
        font_btn = load_font("ui_bold", 12)
        lbl_surf = font_btn.render(label, True, text_color)

        gap = 7
        key_w = 16
        content_w = lbl_surf.get_width() + gap + key_w
        start_x = rect.centerx - content_w // 2

        lbl_rect = lbl_surf.get_rect(midleft=(start_x, rect.centery))
        surface.blit(lbl_surf, lbl_rect)

        draw_keycap(
            surface,
            (lbl_rect.right + gap + key_w // 2, rect.centery),
            key_label,
            bg_color=key_bg,
            text_color=key_fg,
            border_color=key_border,
            height=16,
            min_width=key_w,
            center=True,
        )

    def _render_neutral_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        key_label: str,
        hover_t: float,
        *,
        disabled: bool = False,
    ) -> None:
        """Renders LOAD [L] / RESTART [R] with crisp 70 ms chalk-white border inversion."""
        if disabled:
            bg = COLOR_BTN_DISABLED
            border = COLOR_BTN_DISABLED_BORDER
            text_color = COLOR_BTN_DISABLED_TEXT
            key_bg = COLOR_SURFACE_BORDER
            key_fg = COLOR_BTN_DISABLED_TEXT
        else:
            bg = lerp_color(COLOR_BTN_CONTROL, COLOR_BTN_CONTROL_HOVER, hover_t)
            border = lerp_color(COLOR_BTN_CONTROL_BORDER, COLOR_TEXT_PRIMARY, hover_t)
            text_color = COLOR_TEXT_PRIMARY
            key_bg = lerp_color(COLOR_SURFACE_BORDER, COLOR_INVERT_BG, hover_t)
            key_fg = lerp_color(COLOR_TEXT_PRIMARY, COLOR_INK_DARK, hover_t)

        pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(surface, border, rect, width=1, border_radius=CONTROL_CORNER_RADIUS)

        self._render_labeled_keycap_content(
            surface,
            rect,
            label=label,
            key_label=key_label,
            text_color=text_color,
            key_bg=key_bg,
            key_fg=key_fg,
        )

    def _render_hint_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        hover_t: float,
        *,
        disabled: bool = False,
    ) -> None:
        """Renders Electric Cyan tactical outlined HINT [H], inverting solid cyan on hover."""
        if disabled:
            bg = COLOR_BTN_DISABLED
            border = COLOR_BTN_DISABLED_BORDER
            text_color = COLOR_BTN_DISABLED_TEXT
            key_bg = COLOR_SURFACE_BORDER
            key_fg = COLOR_BTN_DISABLED_TEXT
        else:
            bg = lerp_color(COLOR_ACCENT_CYAN_BG, COLOR_ACCENT_CYAN, hover_t)
            border = COLOR_ACCENT_CYAN
            text_color = lerp_color(COLOR_ACCENT_CYAN, COLOR_INK_DARK, hover_t)
            key_bg = lerp_color(COLOR_ACCENT_CYAN, COLOR_INK_DARK, hover_t)
            key_fg = lerp_color(COLOR_INK_DARK, COLOR_ACCENT_CYAN, hover_t)

        pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            border,
            rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )

        self._render_labeled_keycap_content(
            surface,
            rect,
            label="HINT",
            key_label="H",
            text_color=text_color,
            key_bg=key_bg,
            key_fg=key_fg,
        )

    def _render_autosolve_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        hover_t: float,
        is_solving: bool,
        loader_phase: int,
    ) -> None:
        """Renders the hero Acid Lime AUTO SOLVE [A] CTA and active SOLVING... state."""
        if is_solving:
            # Quantized stepped Acid Lime border heartbeat synchronized with 120 ms loader clock
            step_level = quantized_step((loader_phase % 4) / 4.0, 4)
            pulse_mix = 1.0 - abs(2.0 * step_level - 1.0)
            border = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, pulse_mix)
            pygame.draw.rect(surface, COLOR_SURFACE, rect, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(surface, border, rect, width=1, border_radius=CONTROL_CORNER_RADIUS)

            font_btn = load_font("mono_bold", 12)
            lbl_surf = font_btn.render("SOLVING...", True, COLOR_ACCENT_LIME)

            # 7x7 matrix with pixel_size=2, gap=1 -> 20x20 px emblem inside 34px button
            loader_dim = 7 * 2 + 6 * 1
            gap = 8
            total_w = loader_dim + gap + lbl_surf.get_width()
            start_x = rect.centerx - total_w // 2

            loader_rect = draw_pixel_loader(
                surface,
                (start_x + loader_dim // 2, rect.centery),
                phase=loader_phase,
                grid_size=7,
                pixel_size=2,
                gap=1,
                center=True,
            )
            lbl_rect = lbl_surf.get_rect(midleft=(loader_rect.right + gap, rect.centery))
            surface.blit(lbl_surf, lbl_rect)
            return

        bg = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, hover_t)
        pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_ACCENT_LIME,
            rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )

        self._render_labeled_keycap_content(
            surface,
            rect,
            label="AUTO SOLVE",
            key_label="A",
            text_color=COLOR_INK_DARK,
            key_bg=COLOR_INK_DARK,
            key_fg=COLOR_ACCENT_LIME,
        )

    def _render_ticker(
        self,
        surface: pygame.Surface,
        status_message: str | None,
        is_solving: bool,
    ) -> None:
        """Renders the lower 22px monochrome telemetry / hint ticker strip."""
        pygame.draw.rect(surface, COLOR_BG, self.ticker_rect)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (self.ticker_rect.left, self.ticker_rect.top),
            (self.ticker_rect.right, self.ticker_rect.top),
            width=1,
        )

        font_chevron = load_font("mono_bold", 11)
        font_msg = load_font("mono", 11)

        is_hint = bool(status_message and "HINT" in status_message.upper())
        chevron_color = (
            COLOR_ACCENT_LIME
            if (is_solving or is_hint)
            else COLOR_ACCENT_CYAN
        )
        msg_color = COLOR_TEXT_PRIMARY if status_message else COLOR_TEXT_MUTED
        text = (
            status_message
            if status_message
            else "SYSTEM READY // SELECT A CELL OR PRESS [H] FOR DEDUCTIVE HINT"
        )

        chevron_surf = font_chevron.render(">", True, chevron_color)
        chevron_rect = chevron_surf.get_rect(
            midleft=(self.ticker_rect.x + 28, self.ticker_rect.centery)
        )
        surface.blit(chevron_surf, chevron_rect)

        msg_surf = font_msg.render(text, True, msg_color)
        msg_rect = msg_surf.get_rect(
            midleft=(chevron_rect.right + 8, self.ticker_rect.centery)
        )
        surface.blit(msg_surf, msg_rect)
