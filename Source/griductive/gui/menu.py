"""Graphic Realism start menu screen for Griductive Solver (DESIGN.md §5.5, §6).

Renders the full-viewport tactical title screen shown at game launch with:
- Condensed Swiss-poster ``GRIDUCTIVE // SOLVER`` identity and Editorial Serif tagline.
- Focusable ``START`` (hero Acid Lime CTA) and ``EXIT`` (tactical crimson-accented control)
  options supporting mouse hover/click and keyboard navigation (``↑/↓``, ``W/S``, ``Enter``,
  ``Space``, ``Esc``).
- Deterministic 60 FPS animations: ``180 ms`` entry wipe & ``16px`` diagonal stripe slide,
  ``120 ms`` 4-corner bracket reticle lock-on snap, ``70 ms`` button hover transitions, and
  ``120 ms`` quantized ``7x7`` pixel-matrix heartbeat.
- Right-wing architectural deduction blueprint schematic and two-tone readiness telemetry.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic`` and zero
inspection of hidden puzzle state).
"""

from __future__ import annotations

from typing import Literal

import pygame

from griductive.gui.fx import (
    AUTO_SOLVE_TICK_S,
    HOVER_DURATION_S,
    MODAL_WIPE_DURATION_S,
    RETICLE_SNAP_DURATION_S,
    ease_out_cubic,
    ease_out_expo,
    lerp,
    lerp_color,
    lerp_rect,
    step_towards,
)
from griductive.gui.primitives import (
    draw_crosshair,
    draw_crosshairs,
    draw_diagonal_stripes,
    draw_keycap,
    draw_pixel_loader,
    draw_reticle,
)
from griductive.gui.theme import (
    BOTTOM_BAR_HEIGHT,
    CARD_CORNER_RADIUS,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_ACCENT_LIME_HOVER,
    COLOR_BG,
    COLOR_BORDER_STRONG,
    COLOR_CARD_BACK,
    COLOR_CARD_BG,
    COLOR_FOOTER_BG,
    COLOR_GRID_CROSSHAIR,
    COLOR_HEADER_BG,
    COLOR_HIGHLIGHT_FILL,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_CRIMINAL_BG,
    COLOR_STATUS_INNOCENT,
    COLOR_STRIPE_ALT,
    COLOR_STRIPE_BASE,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_ELEVATED,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_VALUE_CHIP_BG,
    CONTROL_CORNER_RADIUS,
    FPS,
    load_font,
)

MenuAction = Literal["start", "exit"]

_MENU_ACTIONS: tuple[MenuAction, ...] = ("start", "exit")
_TOP_BAR_HEIGHT = 48
_RIGHT_WING_WIDTH = 400
_RETICLE_START_PADDING = 6
_RETICLE_END_PADDING = 2


class StartMenu:
    """Full-viewport Graphic Realism start menu with Start and Exit options."""

    def __init__(self, viewport: pygame.Rect) -> None:
        """Initialises the start menu layout and deterministic animation state."""
        self.viewport = viewport.copy()
        self._selected_index: int = 0
        self._intro_progress: float = 0.0
        self._hover_progress: dict[MenuAction, float] = {"start": 0.0, "exit": 0.0}
        self._hover_driven: bool = False
        self._last_mouse_pos: tuple[int, int] | None = None

        # 120 ms quantized pixel-matrix heartbeat clock
        self._loader_clock_s: float = 0.0
        self._loader_phase: int = 0

        # 120 ms reticle lock-on snap state between START and EXIT buttons
        self._reticle_from_rect: pygame.Rect | None = None
        self._reticle_to_rect: pygame.Rect | None = None
        self._reticle_progress: float = 1.0

        # Precomputed structural layout rectangles
        self.top_bar_rect = pygame.Rect(0, 0, 0, 0)
        self.bottom_bar_rect = pygame.Rect(0, 0, 0, 0)
        self.left_stage_rect = pygame.Rect(0, 0, 0, 0)
        self.right_wing_rect = pygame.Rect(0, 0, 0, 0)
        self.dossier_card_rect = pygame.Rect(0, 0, 0, 0)
        self.schematic_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_start_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_exit_rect = pygame.Rect(0, 0, 0, 0)
        self._recalculate_layout()

        self._reticle_from_rect = self.btn_start_rect.copy()
        self._reticle_to_rect = self.btn_start_rect.copy()

    def _recalculate_layout(self) -> None:
        """Computes crisp Swiss-grid layout rects within the viewport."""
        vp = self.viewport
        self.top_bar_rect = pygame.Rect(vp.x, vp.y, vp.width, _TOP_BAR_HEIGHT)
        self.bottom_bar_rect = pygame.Rect(
            vp.x,
            vp.bottom - BOTTOM_BAR_HEIGHT,
            vp.width,
            BOTTOM_BAR_HEIGHT,
        )

        body_top = self.top_bar_rect.bottom
        body_h = max(0, self.bottom_bar_rect.top - body_top)
        wing_w = min(_RIGHT_WING_WIDTH, max(280, vp.width // 3))
        stage_w = max(320, vp.width - wing_w)

        self.left_stage_rect = pygame.Rect(vp.x, body_top, stage_w, body_h)
        self.right_wing_rect = pygame.Rect(
            self.left_stage_rect.right,
            body_top,
            vp.width - stage_w,
            body_h,
        )

        # Floating Obsidian Schematic & Telemetry card centered inside right wing
        card_w = min(312, max(220, self.right_wing_rect.width - 88))
        card_h = min(516, max(360, self.right_wing_rect.height - 164))
        self.dossier_card_rect = pygame.Rect(0, 0, card_w, card_h)
        self.dossier_card_rect.center = self.right_wing_rect.center

        schem_side = min(264, card_w - 48)
        self.schematic_rect = pygame.Rect(
            self.dossier_card_rect.centerx - schem_side // 2,
            self.dossier_card_rect.top + 54,
            schem_side,
            schem_side,
        )

        # Primary START & EXIT command buttons on the left stage
        btn_x = self.left_stage_rect.left + 72
        btn_w = min(380, max(260, self.left_stage_rect.width - 144))
        btn_h = 56
        btn_gap = 14
        start_y = self.left_stage_rect.top + 420

        self.btn_start_rect = pygame.Rect(btn_x, start_y, btn_w, btn_h)
        self.btn_exit_rect = pygame.Rect(btn_x, start_y + btn_h + btn_gap, btn_w, btn_h)

    def _button_rect_for_index(self, index: int) -> pygame.Rect:
        return self.btn_start_rect if index == 0 else self.btn_exit_rect

    @property
    def selected_index(self) -> int:
        """Index of the currently focused option (``0`` = Start, ``1`` = Exit)."""
        return self._selected_index

    @property
    def selected_action(self) -> MenuAction:
        """Action string of the currently focused option (``'start'`` or ``'exit'``)."""
        return _MENU_ACTIONS[self._selected_index]

    @property
    def intro_progress(self) -> float:
        """Normalized menu entry wipe progress ``0.0 -> 1.0`` (180 ms)."""
        return self._intro_progress

    @property
    def loader_phase(self) -> int:
        """Current integer phase driving the quantized ``7x7`` pixel-matrix loader."""
        return self._loader_phase

    def is_animating(self) -> bool:
        """Returns True while entry wipe or reticle lock-on snap is in progress."""
        return self._intro_progress < 1.0 or self._reticle_progress < 1.0

    def is_reticle_snapping(self) -> bool:
        """Returns True while the 4-corner bracket reticle is snapping between buttons."""
        return self._reticle_progress < 1.0

    def hover_progress(self, key: MenuAction) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'start'`` or ``'exit'``."""
        return self._hover_progress.get(key, 0.0)

    def current_stripe_offset(self) -> int:
        """Returns horizontal diagonal stripe slide offset (``16px -> 0px``) during entry."""
        eased = ease_out_expo(self._intro_progress)
        return int(round(lerp(16.0, 0.0, eased)))

    def get_reticle_state(self) -> tuple[pygame.Rect, int, float]:
        """Returns ``(current_rect, padding_px, progress)`` for the menu selection reticle."""
        target = self._button_rect_for_index(self._selected_index)
        if self._reticle_from_rect is None or self._reticle_to_rect is None:
            return target.copy(), _RETICLE_END_PADDING, 1.0

        eased = ease_out_expo(self._reticle_progress)
        rect = lerp_rect(self._reticle_from_rect, self._reticle_to_rect, eased)
        pad_f = lerp(float(_RETICLE_START_PADDING), float(_RETICLE_END_PADDING), eased)
        padding = int(round(pad_f))
        return rect, padding, self._reticle_progress

    def reset(self) -> None:
        """Resets intro animation and restores focus to ``START``."""
        self._selected_index = 0
        self._intro_progress = 0.0
        self._hover_progress = {"start": 0.0, "exit": 0.0}
        self._hover_driven = False
        self._last_mouse_pos = None
        self._reticle_from_rect = self.btn_start_rect.copy()
        self._reticle_to_rect = self.btn_start_rect.copy()
        self._reticle_progress = 1.0

    def select_index(self, index: int) -> MenuAction:
        """Focuses option ``index`` (clamped to ``0..1``) and triggers 120 ms reticle snap."""
        clamped = max(0, min(len(_MENU_ACTIONS) - 1, int(index)))
        if clamped != self._selected_index:
            current_rect, _, _ = self.get_reticle_state()
            self._selected_index = clamped
            self._reticle_from_rect = current_rect
            self._reticle_to_rect = self._button_rect_for_index(clamped).copy()
            self._reticle_progress = 0.0
        return self.selected_action

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
    ) -> None:
        """Deterministically advances entry wipe, reticle snap, hover blends, and loader clock."""
        elapsed = max(0.0, float(dt))

        # 1. Entry wipe (180 ms)
        if self._intro_progress < 1.0:
            self._intro_progress = min(
                1.0,
                self._intro_progress + (elapsed / MODAL_WIPE_DURATION_S),
            )

        # 2. Selection reticle lock-on snap (120 ms)
        if self._reticle_progress < 1.0:
            self._reticle_progress = min(
                1.0,
                self._reticle_progress + (elapsed / RETICLE_SNAP_DURATION_S),
            )

        # 3. Quantized 120 ms pixel-matrix heartbeat clock
        self._loader_clock_s += elapsed
        if AUTO_SOLVE_TICK_S > 0.0 and self._loader_clock_s >= AUTO_SOLVE_TICK_S:
            ticks = int(self._loader_clock_s // AUTO_SOLVE_TICK_S)
            self._loader_clock_s -= ticks * AUTO_SOLVE_TICK_S
            self._loader_phase = (self._loader_phase + ticks) % 64

        # 4. Crisp 70 ms hover transitions & mouse-movement focus sync
        if mouse_pos is not None:
            self._hover_driven = True
            mouse_moved = self._last_mouse_pos is not None and mouse_pos != self._last_mouse_pos
            self._last_mouse_pos = mouse_pos

            hovered_start = self.btn_start_rect.collidepoint(mouse_pos)
            hovered_exit = self.btn_exit_rect.collidepoint(mouse_pos)
            if mouse_moved:
                if hovered_start:
                    self.select_index(0)
                elif hovered_exit:
                    self.select_index(1)

            hover_step = elapsed / HOVER_DURATION_S if HOVER_DURATION_S > 0 else 1.0
            targets: dict[MenuAction, float] = {
                "start": 1.0 if hovered_start else 0.0,
                "exit": 1.0 if hovered_exit else 0.0,
            }
            for key, target in targets.items():
                self._hover_progress[key] = step_towards(
                    self._hover_progress[key],
                    target,
                    hover_step,
                )

    def finish_animations(self) -> None:
        """Immediately completes all active start menu animations."""
        self._intro_progress = 1.0
        target = self._button_rect_for_index(self._selected_index)
        self._reticle_from_rect = target.copy()
        self._reticle_to_rect = target.copy()
        self._reticle_progress = 1.0
        self._hover_progress = {"start": 0.0, "exit": 0.0}
        self._hover_driven = False

    def handle_click(self, pos: tuple[int, int]) -> MenuAction | None:
        """Processes left-mouse clicks on the Start and Exit buttons."""
        if self.btn_start_rect.collidepoint(pos):
            self.select_index(0)
            return "start"
        if self.btn_exit_rect.collidepoint(pos):
            self.select_index(1)
            return "exit"
        return None

    def handle_key(self, key: int) -> MenuAction | None:
        """Processes keyboard navigation and activation on the start menu.

        - ``↑`` / ``W`` and ``↓`` / ``S`` cycle focus between ``START`` and ``EXIT``.
        - ``Enter`` / ``Keypad Enter`` / ``Space`` activates the currently focused option.
        - ``Esc`` immediately triggers ``'exit'``.
        """
        if key in (pygame.K_UP, pygame.K_w):
            self.select_index((self._selected_index - 1) % len(_MENU_ACTIONS))
            return None
        if key in (pygame.K_DOWN, pygame.K_s):
            self.select_index((self._selected_index + 1) % len(_MENU_ACTIONS))
            return None
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            return self.selected_action
        if key == pygame.K_ESCAPE:
            self.select_index(1)
            return "exit"
        return None

    def render(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int] = (0, 0),
        *,
        puzzle_count: int = 0,
        active_grid_size: int | None = None,
    ) -> None:
        """Renders the Graphic Realism start menu across the full viewport."""
        surface.fill(COLOR_BG)

        # 1. Top obsidian status header & bottom 32px shortcut bar
        self._render_top_bar(surface)
        self._render_bottom_bar(surface)

        # 2. Right architectural diagonal-stripe wing & protocol schematic card
        self._render_right_wing(
            surface,
            puzzle_count=puzzle_count,
            active_grid_size=active_grid_size,
        )

        # 3. Left editorial wordmark stage & Start / Exit command buttons
        self._render_left_stage(surface, mouse_pos=mouse_pos)

    def _render_top_bar(self, surface: pygame.Surface) -> None:
        """Draws the 48px matte obsidian top terminal status strip."""
        bar = self.top_bar_rect
        pygame.draw.rect(surface, COLOR_HEADER_BG, bar)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (bar.left, bar.bottom - 1),
            (bar.right, bar.bottom - 1),
            width=1,
        )

        cy = bar.centery
        # Left Acid Lime live status pip + terminal identifier
        pygame.draw.rect(surface, COLOR_ACCENT_LIME, pygame.Rect(bar.left + 28, cy - 3, 6, 6))
        font_mono_bold = load_font("mono_bold", 11)
        font_mono = load_font("mono", 11)

        id_surf = font_mono_bold.render("GRIDUCTIVE // TERMINAL", True, COLOR_TEXT_PRIMARY)
        id_rect = id_surf.get_rect(midleft=(bar.left + 42, cy))
        surface.blit(id_surf, id_rect)

        sep_x = id_rect.right + 16
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (sep_x, bar.top + 14),
            (sep_x, bar.bottom - 14),
            width=1,
        )

        mode_surf = font_mono.render("BOOT SEQUENCE", True, COLOR_TEXT_MUTED)
        surface.blit(mode_surf, mode_surf.get_rect(midleft=(sep_x + 16, cy)))

        # Right status readout + animated 7x7 Acid Lime pixel-matrix emblem
        ready_surf = font_mono_bold.render("SYSTEM READY", True, COLOR_TEXT_PRIMARY)
        ready_rect = ready_surf.get_rect(midright=(bar.right - 28, cy))
        surface.blit(ready_surf, ready_rect)

        draw_pixel_loader(
            surface,
            (ready_rect.left - 24, cy),
            phase=self._loader_phase,
            grid_size=7,
            pixel_size=2,
            gap=1,
            center=True,
        )

    def _render_left_stage(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws corner crosshairs, Swiss-poster wordmark, editorial tagline, and menu buttons."""
        stage = self.left_stage_rect
        draw_crosshairs(surface, stage, inset=18, size=12, color=COLOR_GRID_CROSSHAIR)

        # Subtle intro slide-in offset (12px -> 0px) via ease_out_expo
        eased = ease_out_expo(self._intro_progress)
        slide_x = int(round(lerp(-12.0, 0.0, eased)))
        x = stage.left + 72 + slide_x
        top = stage.top

        # Vertical Acid Lime registration bar framing the title block
        pygame.draw.rect(
            surface,
            COLOR_ACCENT_LIME,
            pygame.Rect(x - 16, top + 74, 3, 166),
        )

        # Voice 4 (Monospace): Technical eyebrow in Electric Cyan
        font_eyebrow = load_font("mono_bold", 11)
        eyebrow_surf = font_eyebrow.render(
            "TACTICAL DEDUCTION SYSTEM // DPLL-SAT",
            True,
            COLOR_ACCENT_CYAN,
        )
        surface.blit(eyebrow_surf, (x, top + 74))

        # Voice 1 (Condensed Wordmark): Towering Swiss-poster GRIDUCTIVE title
        font_wordmark = load_font("wordmark", 92)
        wordmark_surf = font_wordmark.render("GRIDUCTIVE", True, COLOR_TEXT_PRIMARY)
        surface.blit(wordmark_surf, (x - 3, top + 92))

        # Voice 1b (Tech Display): SOLVER sub-identifier strip
        font_display = load_font("display", 20)
        font_meta = load_font("mono", 11)
        sub_y = top + 208
        pygame.draw.rect(surface, COLOR_ACCENT_LIME, pygame.Rect(x, sub_y + 8, 6, 6))
        solver_surf = font_display.render("SOLVER", True, COLOR_TEXT_PRIMARY)
        surface.blit(solver_surf, (x + 14, sub_y))
        engine_surf = font_meta.render(
            "// FORMAL LOGIC PROOF ENGINE",
            True,
            COLOR_TEXT_MUTED,
        )
        surface.blit(
            engine_surf,
            engine_surf.get_rect(midleft=(x + 14 + solver_surf.get_width() + 12, sub_y + 11)),
        )

        # Structural 1px horizontal divider with Acid Lime anchor segment
        div_y = top + 256
        div_end_x = min(stage.right - 64, x + 540)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (x, div_y),
            (div_end_x, div_y),
            width=1,
        )
        pygame.draw.line(
            surface,
            COLOR_ACCENT_LIME,
            (x, div_y),
            (x + 42, div_y),
            width=2,
        )

        # Voice 2 (Editorial Serif): High-contrast editorial subtitle
        font_serif = load_font("serif", 26)
        tagline_surf = font_serif.render(
            "Deduction Without Guesswork.",
            True,
            COLOR_TEXT_PRIMARY,
        )
        surface.blit(tagline_surf, (x, top + 276))

        # Concise technical rules summary in muted monospace
        font_desc = load_font("mono", 12)
        desc_lines = (
            "Every verdict must be logically forced by revealed clues.",
            "Speculative guesses and contradictions are strictly rejected.",
        )
        desc_y = top + 320
        for line in desc_lines:
            surface.blit(font_desc.render(line, True, COLOR_TEXT_SECONDARY), (x, desc_y))
            desc_y += 20

        # Command block eyebrow
        font_cmd = load_font("mono_bold", 10)
        surface.blit(
            font_cmd.render("COMMAND // SELECT OPERATION", True, COLOR_TEXT_MUTED),
            (self.btn_start_rect.left, self.btn_start_rect.top - 22),
        )

        # Menu options: START & EXIT
        self._render_menu_button(
            surface,
            rect=self.btn_start_rect,
            action="start",
            index_tag="01",
            label="START",
            subtitle="LAUNCH DEDUCTION SESSION",
            key_label="Enter",
            is_focused=(self._selected_index == 0),
            mouse_pos=mouse_pos,
        )
        self._render_menu_button(
            surface,
            rect=self.btn_exit_rect,
            action="exit",
            index_tag="02",
            label="EXIT",
            subtitle="TERMINATE APPLICATION",
            key_label="Esc",
            is_focused=(self._selected_index == 1),
            mouse_pos=mouse_pos,
        )

        # Animated 4-corner stark white bracket reticle snapping to focused button
        reticle_rect, reticle_pad, _ = self.get_reticle_state()
        draw_reticle(surface, reticle_rect, arm=10, thickness=2, padding=reticle_pad)

    def _render_menu_button(
        self,
        surface: pygame.Surface,
        *,
        rect: pygame.Rect,
        action: MenuAction,
        index_tag: str,
        label: str,
        subtitle: str,
        key_label: str,
        is_focused: bool,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws a crisp Graphic Realism Start or Exit command button."""
        if self._hover_driven:
            hover_t = ease_out_cubic(self._hover_progress[action])
        else:
            hover_t = 1.0 if rect.collidepoint(mouse_pos) else 0.0

        active_t = max(hover_t, 1.0 if is_focused else 0.0)

        if action == "start":
            # Hero CTA: Stark White unfocused -> Acid Lime focused -> bright Acid Lime hovered
            if is_focused:
                bg = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, hover_t)
                rail_color = COLOR_ACCENT_LIME_HOVER
            else:
                bg = lerp_color(COLOR_INVERT_BG, COLOR_ACCENT_LIME, hover_t)
                rail_color = COLOR_ACCENT_LIME
            border = bg
            text_color = COLOR_INK_DARK
            sub_color = (42, 46, 54)
            idx_color = COLOR_INK_DARK
            sep_color = (40, 44, 52)
            key_bg = COLOR_INK_DARK
            key_fg = bg
        else:
            # Tactical Exit: Matte elevated slate -> tinted Signal Crimson on focus/hover
            bg = lerp_color(COLOR_SURFACE_ELEVATED, COLOR_STATUS_CRIMINAL_BG, active_t)
            border = lerp_color(COLOR_BORDER_STRONG, COLOR_STATUS_CRIMINAL, active_t)
            rail_color = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t)
            text_color = COLOR_TEXT_PRIMARY
            sub_color = lerp_color(COLOR_TEXT_MUTED, COLOR_TEXT_SECONDARY, active_t)
            idx_color = lerp_color(COLOR_TEXT_MUTED, COLOR_STATUS_CRIMINAL, active_t)
            sep_color = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t * 0.6)
            key_bg = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t)
            key_fg = COLOR_TEXT_PRIMARY

        pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(surface, border, rect, width=1, border_radius=CONTROL_CORNER_RADIUS)

        # Left 4px vertical tactical rail
        pygame.draw.rect(
            surface,
            rail_color,
            pygame.Rect(rect.left, rect.top, 4, rect.height),
            border_top_left_radius=CONTROL_CORNER_RADIUS,
            border_bottom_left_radius=CONTROL_CORNER_RADIUS,
        )

        # Index number column ("01" / "02")
        font_idx = load_font("mono_bold", 12)
        idx_surf = font_idx.render(index_tag, True, idx_color)
        idx_rect = idx_surf.get_rect(center=(rect.left + 28, rect.centery))
        surface.blit(idx_surf, idx_rect)

        sep_x = rect.left + 50
        pygame.draw.line(
            surface,
            sep_color,
            (sep_x, rect.top + 10),
            (sep_x, rect.bottom - 10),
            width=1,
        )

        # Primary button label + micro technical subtitle
        font_lbl = load_font("ui_bold", 16)
        font_sub = load_font("mono", 10)
        lbl_surf = font_lbl.render(label, True, text_color)
        sub_surf = font_sub.render(subtitle, True, sub_color)

        text_x = sep_x + 16
        surface.blit(lbl_surf, (text_x, rect.top + 10))
        surface.blit(sub_surf, (text_x, rect.top + 33))

        # Right-aligned inverted keycap badge
        key_font = load_font("mono_bold", 10)
        key_w = max(24, key_font.size(key_label)[0] + 12)
        draw_keycap(
            surface,
            (rect.right - 16 - key_w, rect.centery - 10),
            key_label,
            bg_color=key_bg,
            text_color=key_fg,
            height=20,
            min_width=key_w,
            padding_x=6,
            font_size=10,
        )

    def _render_right_wing(
        self,
        surface: pygame.Surface,
        *,
        puzzle_count: int,
        active_grid_size: int | None,
    ) -> None:
        """Draws the 45-degree striped right wing, deduction blueprint schematic, and telemetry."""
        wing = self.right_wing_rect
        draw_diagonal_stripes(
            surface,
            wing,
            stripe_color=COLOR_STRIPE_ALT,
            bg_color=COLOR_STRIPE_BASE,
            stride=16,
            stripe_width=6,
            offset=self.current_stripe_offset(),
        )
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (wing.left, wing.top),
            (wing.left, wing.bottom),
            width=1,
        )

        # Floating Obsidian Schematic & Readiness Card
        card = self.dossier_card_rect
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_INSPECTOR,
            card,
            border_radius=CARD_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            card,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )
        draw_crosshairs(surface, card, inset=8, size=6, color=COLOR_GRID_CROSSHAIR)

        font_eyebrow = load_font("mono_bold", 10)
        header_cy = card.top + 18
        pygame.draw.rect(
            surface,
            COLOR_ACCENT_CYAN,
            pygame.Rect(card.left + 14, header_cy - 2, 4, 4),
        )
        surface.blit(
            font_eyebrow.render("PROTOCOL // DEDUCTION GRID", True, COLOR_TEXT_SECONDARY),
            (card.left + 24, header_cy - 6),
        )
        grid_tag = f"{active_grid_size}x{active_grid_size}" if active_grid_size else "NxN"
        tag_surf = font_eyebrow.render(grid_tag, True, COLOR_TEXT_MUTED)
        surface.blit(tag_surf, tag_surf.get_rect(midright=(card.right - 14, header_cy)))

        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (card.left + 14, card.top + 36),
            (card.right - 14, card.top + 36),
            width=1,
        )

        # Procedural 3x3 deduction blueprint diagram (purely decorative — Boundary 4 safe)
        self._render_blueprint_schematic(surface)

        # Structural divider above telemetry split-rows
        div_y = self.schematic_rect.bottom + 18
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (card.left + 14, div_y),
            (card.right - 14, div_y),
            width=1,
        )

        # Marathon two-tone split-rows (65% dark label | 35% silver value chip)
        archive_val = f"{puzzle_count:02d} READY" if puzzle_count > 0 else "READY"
        board_val = f"{active_grid_size}x{active_grid_size} GRID" if active_grid_size else "STANDBY"
        rows = (
            ("ARCHIVE", archive_val),
            ("ACTIVE BOARD", board_val),
            ("SOLVER CORE", "DPLL-SAT"),
            ("STATUS", "STANDBY"),
        )

        font_lbl = load_font("mono_bold", 10)
        font_val = load_font("mono_bold", 10)
        row_x = card.left + 14
        row_w = card.width - 28
        left_w = int(row_w * 0.62)
        right_w = row_w - left_w
        row_h = 24
        row_gap = 6
        row_y = div_y + 14

        for label, value in rows:
            left_rect = pygame.Rect(row_x, row_y, left_w, row_h)
            right_rect = pygame.Rect(left_rect.right, row_y, right_w, row_h)
            full_rect = left_rect.union(right_rect)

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
                full_rect,
                width=1,
                border_radius=CONTROL_CORNER_RADIUS,
            )

            lbl_surf = font_lbl.render(label, True, COLOR_TEXT_SECONDARY)
            lbl_rect = lbl_surf.get_rect(midleft=(left_rect.left + 8, left_rect.centery))
            surface.blit(lbl_surf, lbl_rect)
            val_surf = font_val.render(value, True, COLOR_INK_DARK)
            surface.blit(val_surf, val_surf.get_rect(center=right_rect.center))
            row_y += row_h + row_gap

        # Bottom serial note inside card
        font_foot = load_font("mono", 9)
        foot_surf = font_foot.render(
            "BOUNDARY-4 ISOLATED // ZERO HIDDEN LEAKS",
            True,
            COLOR_TEXT_MUTED,
        )
        surface.blit(foot_surf, foot_surf.get_rect(midbottom=(card.centerx, card.bottom - 12)))

    def _render_blueprint_schematic(self, surface: pygame.Surface) -> None:
        """Draws a purely decorative 3x3 tactical schematic encoding the visual legend."""
        box = self.schematic_rect
        pygame.draw.rect(surface, COLOR_BG, box, border_radius=CARD_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            box,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )

        axis_pad = 22
        gap = 6
        inner_x = box.left + axis_pad
        inner_y = box.top + axis_pad
        inner_w = box.width - axis_pad - 10
        inner_h = box.height - axis_pad - 10
        cell_w = (inner_w - gap * 2) // 3
        cell_h = (inner_h - gap * 2) // 3

        font_axis = load_font("mono_bold", 10)
        font_tag = load_font("mono_bold", 9)

        cols = ("A", "B", "C")
        rows = ("1", "2", "3")

        # Decorative cell roles illustrating the visual system without reading puzzle state
        innocent_cells = {"A1", "B3"}
        criminal_cells = {"C2"}
        cyan_region_cells = {"B1", "A2", "B2"}
        forced_cell = "C1"

        for c_idx, col_lbl in enumerate(cols):
            cx = inner_x + c_idx * (cell_w + gap) + cell_w // 2
            col_surf = font_axis.render(col_lbl, True, COLOR_TEXT_MUTED)
            surface.blit(col_surf, col_surf.get_rect(center=(cx, box.top + 11)))

        for r_idx, row_lbl in enumerate(rows):
            cy = inner_y + r_idx * (cell_h + gap) + cell_h // 2
            row_surf = font_axis.render(row_lbl, True, COLOR_TEXT_MUTED)
            surface.blit(row_surf, row_surf.get_rect(center=(box.left + 11, cy)))

        forced_rect: pygame.Rect | None = None
        for r_idx, row_lbl in enumerate(rows):
            for c_idx, col_lbl in enumerate(cols):
                coord = f"{col_lbl}{row_lbl}"
                cx = inner_x + c_idx * (cell_w + gap)
                cy = inner_y + r_idx * (cell_h + gap)
                cell_rect = pygame.Rect(cx, cy, cell_w, cell_h)

                if coord in innocent_cells:
                    pygame.draw.rect(
                        surface,
                        COLOR_CARD_BG,
                        cell_rect,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    band = pygame.Rect(cell_rect.left, cell_rect.top, cell_rect.width, 13)
                    pygame.draw.rect(
                        surface,
                        COLOR_STATUS_INNOCENT,
                        band,
                        border_top_left_radius=CARD_CORNER_RADIUS,
                        border_top_right_radius=CARD_CORNER_RADIUS,
                    )
                    pygame.draw.rect(
                        surface,
                        COLOR_STATUS_INNOCENT,
                        cell_rect,
                        width=1,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    t_surf = font_tag.render(coord, True, COLOR_INK_DARK)
                    surface.blit(t_surf, t_surf.get_rect(midleft=(band.left + 4, band.centery)))
                    # Recessed clue bars
                    bar1 = pygame.Rect(
                        cell_rect.left + 6, cell_rect.top + 20, cell_rect.width - 12, 6
                    )
                    bar2 = pygame.Rect(
                        cell_rect.left + 6, cell_rect.top + 32, cell_rect.width - 20, 4
                    )
                    pygame.draw.rect(surface, COLOR_SURFACE_INSPECTOR, bar1)
                    pygame.draw.rect(surface, COLOR_SURFACE_BORDER, bar2)
                elif coord in criminal_cells:
                    pygame.draw.rect(
                        surface,
                        COLOR_CARD_BG,
                        cell_rect,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    band = pygame.Rect(cell_rect.left, cell_rect.top, cell_rect.width, 13)
                    pygame.draw.rect(
                        surface,
                        COLOR_STATUS_CRIMINAL,
                        band,
                        border_top_left_radius=CARD_CORNER_RADIUS,
                        border_top_right_radius=CARD_CORNER_RADIUS,
                    )
                    pygame.draw.rect(
                        surface,
                        COLOR_STATUS_CRIMINAL,
                        cell_rect,
                        width=1,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    t_surf = font_tag.render(coord, True, COLOR_TEXT_PRIMARY)
                    surface.blit(t_surf, t_surf.get_rect(midleft=(band.left + 4, band.centery)))
                    bar1 = pygame.Rect(
                        cell_rect.left + 6, cell_rect.top + 20, cell_rect.width - 12, 6
                    )
                    bar2 = pygame.Rect(
                        cell_rect.left + 6, cell_rect.top + 32, cell_rect.width - 18, 4
                    )
                    pygame.draw.rect(surface, COLOR_SURFACE_INSPECTOR, bar1)
                    pygame.draw.rect(surface, COLOR_SURFACE_BORDER, bar2)
                else:
                    pygame.draw.rect(
                        surface,
                        COLOR_CARD_BACK,
                        cell_rect,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    pygame.draw.rect(
                        surface,
                        COLOR_SURFACE_BORDER,
                        cell_rect,
                        width=1,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    draw_crosshair(
                        surface,
                        cell_rect.center,
                        size=10,
                        color=COLOR_GRID_CROSSHAIR,
                    )
                    c_surf = font_tag.render(coord, True, COLOR_TEXT_MUTED)
                    surface.blit(c_surf, (cell_rect.left + 4, cell_rect.top + 3))

                if coord in cyan_region_cells:
                    wash = pygame.Surface(cell_rect.size, pygame.SRCALPHA)
                    wash.fill(COLOR_HIGHLIGHT_FILL)
                    surface.blit(wash, cell_rect.topleft)
                    pygame.draw.rect(
                        surface,
                        COLOR_ACCENT_CYAN,
                        cell_rect,
                        width=1,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    pygame.draw.rect(
                        surface,
                        COLOR_ACCENT_CYAN,
                        pygame.Rect(cell_rect.right - 6, cell_rect.top + 3, 3, 3),
                    )

                if coord == forced_cell:
                    forced_rect = cell_rect
                    pygame.draw.rect(
                        surface,
                        COLOR_ACCENT_LIME,
                        cell_rect,
                        width=1,
                        border_radius=CARD_CORNER_RADIUS,
                    )
                    pygame.draw.rect(
                        surface,
                        COLOR_ACCENT_LIME,
                        pygame.Rect(cell_rect.right - 7, cell_rect.top + 3, 4, 4),
                    )

        if forced_rect is not None:
            draw_reticle(surface, forced_rect, arm=7, thickness=2, padding=2)

    def _render_bottom_bar(self, surface: pygame.Surface) -> None:
        """Draws the 32px bottom utility bar matching the in-game HUD footer."""
        bar = self.bottom_bar_rect
        pygame.draw.rect(surface, COLOR_FOOTER_BG, bar)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (bar.left, bar.top),
            (bar.right, bar.top),
            width=1,
        )

        shortcuts = (
            ("ARROWS", "Navigate"),
            ("Enter", "Confirm"),
            ("LMB", "Select"),
            ("Esc", "Exit"),
        )
        font_lbl = load_font("mono", 11)
        x = bar.left + 28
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
            x = lbl_rect.right + 14

        font_tag = load_font("mono_bold", 11)
        tag_surf = font_tag.render("DPLL // BOUNDARY-4", True, COLOR_TEXT_MUTED)
        tag_rect = tag_surf.get_rect(midright=(bar.right - 28, cy))
        surface.blit(tag_surf, tag_rect)

        pip_rect = pygame.Rect(tag_rect.left - 10, cy - 2, 4, 4)
        pygame.draw.rect(surface, COLOR_ACCENT_CYAN, pip_rect)
