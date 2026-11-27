"""Full-width Marathon-style modal banner overlays for Griductive GUI (DESIGN.md §5.4, §6).

Provides deterministic, 60 FPS-animated modal overlays:
- ``puzzle_solved``: Victory band with completion stats and ``LOAD NEXT`` / ``RESTART`` actions.
- ``load_picker``: Tactical puzzle archive selector for built-in and file-based puzzles.
- ``pause_menu``: In-game pause band with ``CONTINUE``, ``PUZZLE SELECTOR``, and ``MAIN MENU``.
- ``confirm_exit``: Full-width ``CONFIRM EXIT`` banner triggered via ``Esc``.
- ``confirm_restart``: Full-width ``CONFIRM RESTART`` guard when in-progress deductions exist.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import pygame

from griductive.gui.fx import (
    HOVER_DURATION_S,
    MODAL_WIPE_DURATION_S,
    ease_out_cubic,
    ease_out_expo,
    lerp,
    lerp_color,
    step_towards,
)
from griductive.gui.primitives import (
    draw_crosshairs,
    draw_diagonal_stripes,
    draw_keycap,
    draw_reticle,
)
from griductive.gui.theme import (
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_BORDER_STRONG,
    COLOR_BTN_CONTROL_HOVER,
    COLOR_GRID_CROSSHAIR,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_STATUS_CRIMINAL,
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
    ColorRGB,
    load_font,
)

OverlayKind = Literal[
    "puzzle_solved",
    "load_picker",
    "pause_menu",
    "confirm_exit",
    "confirm_restart",
]

_MODAL_BACKDROP_RGBA = (8, 9, 12, 200)
_MODAL_HAIRLINE: ColorRGB = (42, 47, 61)  # #2A2F3D (DESIGN.md §5.4)
_BAND_HEIGHT_STANDARD = 220
_BAND_HEIGHT_PAUSE = 276
_BAND_HEIGHT_PICKER = 292
_MAX_VISIBLE_OPTIONS = 4
_PAUSE_ACTIONS: tuple[str, ...] = ("continue", "puzzle_selector", "main_menu")


@dataclass(frozen=True)
class PuzzleOption:
    """Selectable entry shown in the Load Puzzle Picker overlay."""

    puzzle_id: str
    title: str
    size: int
    source: Any
    subtitle: str = ""


@dataclass(frozen=True)
class SolvedStats:
    """Completion telemetry displayed in the Puzzle Solved banner."""

    board_size: int
    total_cells: int
    steps: int
    elapsed_s: float
    clues_revealed: int
    mode: str = "MANUAL"


def format_duration(elapsed_s: float) -> str:
    """Formats elapsed seconds as ``MM:SS`` monospace telemetry."""
    total_seconds = max(0, int(round(elapsed_s)))
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{seconds:02d}"


class ModalOverlay:
    """Manages active full-width modal banners, wipe animations, and input routing."""

    def __init__(self, viewport: pygame.Rect) -> None:
        """Initialises the overlay manager bound to the application viewport."""
        self.viewport = viewport.copy()
        self._kind: OverlayKind | None = None
        self._wipe_progress: float = 1.0
        self._hover_progress: dict[str, float] = {"primary": 0.0, "secondary": 0.0}
        self._hover_driven: bool = False

        # Overlay-specific state
        self._solved_stats: SolvedStats | None = None
        self._options: tuple[PuzzleOption, ...] = ()
        self._selected_index: int = 0
        self._scroll_offset: int = 0
        self._active_puzzle_id: str | None = None
        self._pause_index: int = 0

        # Hit-testable layout rectangles updated whenever an overlay opens
        self.band_rect = pygame.Rect(0, 0, viewport.width, _BAND_HEIGHT_STANDARD)
        self.stripe_wing_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_primary_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_secondary_rect = pygame.Rect(0, 0, 0, 0)
        self.option_rects: list[pygame.Rect] = []
        self.pause_rects: list[pygame.Rect] = []
        self.btn_pause_continue_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_pause_selector_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_pause_menu_rect = pygame.Rect(0, 0, 0, 0)

    @property
    def active_kind(self) -> OverlayKind | None:
        """Returns the currently open overlay kind, or ``None`` if closed."""
        return self._kind

    @property
    def is_open(self) -> bool:
        """Returns True when any modal overlay is active."""
        return self._kind is not None

    @property
    def wipe_progress(self) -> float:
        """Normalized modal banner unfold progress ``0.0 -> 1.0`` (180 ms)."""
        return self._wipe_progress

    @property
    def solved_stats(self) -> SolvedStats | None:
        """Returns the active ``SolvedStats`` when ``puzzle_solved`` is open."""
        return self._solved_stats

    @property
    def options(self) -> tuple[PuzzleOption, ...]:
        """Returns the list of ``PuzzleOption`` entries in the Load Picker."""
        return self._options

    @property
    def selected_index(self) -> int:
        """Index of the currently highlighted puzzle option in ``load_picker``."""
        return self._selected_index

    @property
    def selected_option(self) -> PuzzleOption | None:
        """Currently highlighted ``PuzzleOption`` in ``load_picker``, if any."""
        if 0 <= self._selected_index < len(self._options):
            return self._options[self._selected_index]
        return None

    @property
    def pause_selected_index(self) -> int:
        """Index of the currently focused item in ``pause_menu`` (0..2)."""
        return self._pause_index

    @property
    def pause_selected_action(self) -> str:
        """Action string of the currently focused item in ``pause_menu``."""
        return _PAUSE_ACTIONS[self._pause_index]

    def is_animating(self) -> bool:
        """Returns True while the 180 ms modal banner wipe is still unfolding."""
        return self._kind is not None and self._wipe_progress < 1.0

    def hover_progress(self, key: str) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'primary'`` or ``'secondary'``."""
        return self._hover_progress.get(key, 0.0)

    def current_band_rect(self) -> pygame.Rect:
        """Computes the current animated band rectangle unfolding from vertical center."""
        eased = ease_out_expo(self._wipe_progress)
        height = max(2, int(round(self.band_rect.height * eased)))
        rect = pygame.Rect(self.band_rect.x, 0, self.band_rect.width, height)
        rect.centery = self.band_rect.centery
        return rect

    def current_stripe_offset(self) -> int:
        """Returns horizontal stripe slide offset (``16px -> 0px``) during banner wipe."""
        eased = ease_out_expo(self._wipe_progress)
        return int(round(lerp(16.0, 0.0, eased)))

    def open_solved(self, stats: SolvedStats) -> None:
        """Opens the full-width ``PUZZLE SOLVED`` victory banner."""
        self._solved_stats = stats
        self._open("puzzle_solved")

    def open_load_picker(
        self,
        options: Sequence[PuzzleOption],
        active_puzzle_id: str | None = None,
    ) -> None:
        """Opens the full-width ``LOAD PUZZLE`` archive picker overlay."""
        self._options = tuple(options)
        self._active_puzzle_id = active_puzzle_id
        self._selected_index = 0
        if active_puzzle_id is not None:
            for idx, opt in enumerate(self._options):
                if opt.puzzle_id == active_puzzle_id:
                    self._selected_index = idx
                    break
        self._scroll_offset = 0
        self._clamp_scroll()
        self._open("load_picker")

    def open_pause_menu(self) -> None:
        """Opens the full-width ``GAME PAUSED`` overlay with Continue, Selector, and Main Menu."""
        self._pause_index = 0
        self._open("pause_menu")

    def open_confirm_exit(self) -> None:
        """Opens the full-width ``CONFIRM EXIT`` banner."""
        self._open("confirm_exit")

    def open_confirm_restart(self) -> None:
        """Opens the full-width ``CONFIRM RESTART`` guard banner."""
        self._open("confirm_restart")

    def close(self) -> None:
        """Dismisses the active overlay and clears transient animation state."""
        self._kind = None
        self._wipe_progress = 1.0
        self._hover_progress = {"primary": 0.0, "secondary": 0.0}
        self._hover_driven = False
        self.option_rects.clear()
        self.pause_rects.clear()

    def _open(self, kind: OverlayKind) -> None:
        self._kind = kind
        self._wipe_progress = 0.0
        self._hover_progress = {"primary": 0.0, "secondary": 0.0}
        self._hover_driven = False
        self._recalculate_layout()

    def _recalculate_layout(self) -> None:
        """Calculates full-width band, diagonal stripe wing, option rows, and action buttons."""
        if self._kind == "load_picker":
            band_h = _BAND_HEIGHT_PICKER
        elif self._kind == "pause_menu":
            band_h = _BAND_HEIGHT_PAUSE
        else:
            band_h = _BAND_HEIGHT_STANDARD
        band_y = self.viewport.centery - band_h // 2
        self.band_rect = pygame.Rect(self.viewport.x, band_y, self.viewport.width, band_h)

        wing_w = self.band_rect.width // 3
        self.stripe_wing_rect = pygame.Rect(
            self.band_rect.right - wing_w,
            self.band_rect.y + 1,
            wing_w,
            max(0, self.band_rect.height - 2),
        )

        content_x = self.band_rect.x + 56
        btn_h = 40
        btn_w_primary = 186
        btn_w_secondary = 164
        btn_gap = 8
        btn_y = self.band_rect.bottom - btn_h - 24

        self.btn_primary_rect = pygame.Rect(content_x, btn_y, btn_w_primary, btn_h)
        self.btn_secondary_rect = pygame.Rect(
            self.btn_primary_rect.right + btn_gap,
            btn_y,
            btn_w_secondary,
            btn_h,
        )

        self.option_rects = []
        self.pause_rects = []
        if self._kind == "load_picker":
            list_x = content_x
            list_y = self.band_rect.y + 88
            list_w = self.stripe_wing_rect.left - content_x - 36
            row_h = 30
            row_gap = 4
            visible_count = min(_MAX_VISIBLE_OPTIONS, len(self._options))
            for idx in range(visible_count):
                ry = list_y + idx * (row_h + row_gap)
                self.option_rects.append(pygame.Rect(list_x, ry, max(240, list_w), row_h))
        elif self._kind == "pause_menu":
            p_w = min(380, self.stripe_wing_rect.left - content_x - 36)
            p_h = 42
            p_gap = 8
            p_y = self.band_rect.y + 94
            for idx in range(len(_PAUSE_ACTIONS)):
                ry = p_y + idx * (p_h + p_gap)
                self.pause_rects.append(pygame.Rect(content_x, ry, max(240, p_w), p_h))
            self.btn_pause_continue_rect = self.pause_rects[0]
            self.btn_pause_selector_rect = self.pause_rects[1]
            self.btn_pause_menu_rect = self.pause_rects[2]
            self.btn_primary_rect = self.btn_pause_continue_rect.copy()
            self.btn_secondary_rect = self.btn_pause_selector_rect.copy()

    def _clamp_scroll(self) -> None:
        if not self._options:
            self._selected_index = 0
            self._scroll_offset = 0
            return
        self._selected_index = max(0, min(len(self._options) - 1, self._selected_index))
        if self._selected_index < self._scroll_offset:
            self._scroll_offset = self._selected_index
        elif self._selected_index >= self._scroll_offset + _MAX_VISIBLE_OPTIONS:
            self._scroll_offset = self._selected_index - _MAX_VISIBLE_OPTIONS + 1

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
    ) -> None:
        """Deterministically advances the 180 ms modal wipe and 70 ms button hover states."""
        if self._kind is None:
            return
        elapsed = max(0.0, float(dt))

        if self._wipe_progress < 1.0:
            self._wipe_progress = min(
                1.0,
                self._wipe_progress + (elapsed / MODAL_WIPE_DURATION_S),
            )

        if mouse_pos is not None:
            self._hover_driven = True
            hover_step = elapsed / HOVER_DURATION_S if HOVER_DURATION_S > 0 else 1.0
            targets = {
                "primary": 1.0 if self.btn_primary_rect.collidepoint(mouse_pos) else 0.0,
                "secondary": 1.0 if self.btn_secondary_rect.collidepoint(mouse_pos) else 0.0,
            }
            for key, target in targets.items():
                self._hover_progress[key] = step_towards(
                    self._hover_progress[key],
                    target,
                    hover_step,
                )

    def finish_animations(self) -> None:
        """Immediately completes the modal wipe animation."""
        self._wipe_progress = 1.0
        self._hover_progress = {"primary": 0.0, "secondary": 0.0}
        self._hover_driven = False

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        """Processes left-click events inside the active modal overlay.

        Returns:
            Action string (``'load_next'``, ``'restart'``, ``'load_selected'``,
            ``'continue'``, ``'puzzle_selector'``, ``'main_menu'``,
            ``'confirm_exit'``, ``'confirm_restart'``, ``'cancel'``, ``'select_option'``)
            or ``None`` if click was unhandled.
        """
        if self._kind is None:
            return None

        if self._kind == "pause_menu":
            for idx, rect in enumerate(self.pause_rects):
                if rect.collidepoint(pos):
                    self._pause_index = idx
                    return _PAUSE_ACTIONS[idx]
            if not self.band_rect.collidepoint(pos):
                return "continue"
            return None

        if self._kind == "load_picker":
            for visible_idx, rect in enumerate(self.option_rects):
                if rect.collidepoint(pos):
                    actual_idx = self._scroll_offset + visible_idx
                    if actual_idx < len(self._options):
                        if actual_idx == self._selected_index:
                            return "load_selected"
                        self._selected_index = actual_idx
                        return "select_option"

        if self.btn_primary_rect.collidepoint(pos):
            return self._primary_action()
        if self.btn_secondary_rect.collidepoint(pos):
            return self._secondary_action()

        # Clicking outside the horizontal band dismisses non-destructive overlays
        if not self.band_rect.collidepoint(pos):
            return "cancel"
        return None

    def handle_key(self, key: int) -> str | None:
        """Processes keyboard events while a modal overlay is open."""
        if self._kind is None:
            return None

        if self._kind == "pause_menu":
            if key == pygame.K_ESCAPE:
                return "continue"
            if key in (pygame.K_UP, pygame.K_w):
                self._pause_index = (self._pause_index - 1) % len(_PAUSE_ACTIONS)
                return "select_option"
            if key in (pygame.K_DOWN, pygame.K_s):
                self._pause_index = (self._pause_index + 1) % len(_PAUSE_ACTIONS)
                return "select_option"
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                return _PAUSE_ACTIONS[self._pause_index]
            if key in (pygame.K_c, ord("c"), ord("C")):
                return "continue"
            if key in (pygame.K_p, ord("p"), ord("P")):
                return "puzzle_selector"
            if key in (pygame.K_m, ord("m"), ord("M")):
                return "main_menu"
            return None

        if key == pygame.K_ESCAPE:
            return "cancel"

        if self._kind == "load_picker":
            if key in (pygame.K_UP, pygame.K_w):
                if self._options:
                    self._selected_index = max(0, self._selected_index - 1)
                    self._clamp_scroll()
                return "select_option"
            if key in (pygame.K_DOWN, pygame.K_s):
                if self._options:
                    self._selected_index = min(len(self._options) - 1, self._selected_index + 1)
                    self._clamp_scroll()
                return "select_option"
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                return "load_selected" if self._options else "cancel"
            return None

        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return self._primary_action()

        if self._kind == "puzzle_solved":
            if key in (pygame.K_r, ord("r"), ord("R")):
                return "restart"
            if key in (pygame.K_n, ord("n"), ord("N"), pygame.K_l, ord("l"), ord("L")):
                return "load_next"
            return None

        if self._kind in ("confirm_exit", "confirm_restart"):
            if key in (pygame.K_y, ord("y"), ord("Y")):
                return self._primary_action()
            if key in (pygame.K_n, ord("n"), ord("N")):
                return "cancel"
            if self._kind == "confirm_restart" and key in (pygame.K_r, ord("r"), ord("R")):
                return "confirm_restart"
            return None

        return None

    def _primary_action(self) -> str:
        if self._kind == "puzzle_solved":
            return "load_next"
        if self._kind == "load_picker":
            return "load_selected" if self._options else "cancel"
        if self._kind == "confirm_exit":
            return "confirm_exit"
        return "confirm_restart"

    def _secondary_action(self) -> str:
        if self._kind == "puzzle_solved":
            return "restart"
        return "cancel"

    def _accent_color(self) -> ColorRGB:
        if self._kind == "puzzle_solved":
            return COLOR_STATUS_INNOCENT
        if self._kind == "load_picker":
            return COLOR_ACCENT_CYAN
        if self._kind == "pause_menu":
            return COLOR_ACCENT_LIME
        if self._kind == "confirm_restart":
            return COLOR_REFUSAL_NOT_PROVABLE
        return COLOR_STATUS_CRIMINAL

    def render(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int] = (0, 0),
    ) -> None:
        """Renders the dimmed backdrop and full-width Marathon-style modal band."""
        if self._kind is None:
            return

        # 1. Dimmed translucent backdrop covering the viewport
        backdrop = pygame.Surface(self.viewport.size, pygame.SRCALPHA)
        backdrop_alpha = int(round(_MODAL_BACKDROP_RGBA[3] * ease_out_cubic(self._wipe_progress)))
        backdrop.fill((*_MODAL_BACKDROP_RGBA[:3], max(0, min(255, backdrop_alpha))))
        surface.blit(backdrop, self.viewport.topleft)

        # 2. Animated horizontal obsidian band unfolding vertically from center
        active_band = self.current_band_rect()
        prev_clip = surface.get_clip()
        surface.set_clip(active_band.clip(prev_clip))

        try:
            pygame.draw.rect(surface, COLOR_BG, self.band_rect)

            # Right-third 45-degree matte diagonal stripes sliding in 16px during wipe
            draw_diagonal_stripes(
                surface,
                self.stripe_wing_rect,
                stripe_color=COLOR_STRIPE_ALT,
                bg_color=COLOR_STRIPE_BASE,
                stride=16,
                stripe_width=6,
                offset=self.current_stripe_offset(),
            )
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (self.stripe_wing_rect.left, self.band_rect.top),
                (self.stripe_wing_rect.left, self.band_rect.bottom),
                width=1,
            )

            # Left 4px semantic accent rail
            accent = self._accent_color()
            pygame.draw.rect(
                surface,
                accent,
                pygame.Rect(self.band_rect.left, self.band_rect.top, 4, self.band_rect.height),
            )

            # Subtle registration crosshairs in the band corners
            draw_crosshairs(
                surface,
                self.band_rect,
                inset=14,
                size=10,
                color=COLOR_GRID_CROSSHAIR,
            )

            # Overlay-specific body content
            if self._kind == "puzzle_solved":
                self._render_solved_body(surface)
            elif self._kind == "load_picker":
                self._render_load_picker_body(surface, mouse_pos)
            elif self._kind == "pause_menu":
                self._render_pause_menu_body(surface, mouse_pos)
            elif self._kind == "confirm_exit":
                self._render_confirm_body(
                    surface,
                    eyebrow="SYSTEM // SESSION TERMINATION",
                    headline="EXIT TO DESKTOP",
                    detail=(
                        "Terminate the active deduction session and close Griductive Solver. "
                        "Unsaved board progress will be discarded."
                    ),
                    accent=accent,
                )
            elif self._kind == "confirm_restart":
                self._render_confirm_body(
                    surface,
                    eyebrow="SYSTEM // BOARD RESET",
                    headline="RESTART PUZZLE",
                    detail=(
                        "Reset the board to its initial revealed clues and clear all proved "
                        "verdicts, highlights, and deduction telemetry."
                    ),
                    accent=accent,
                )

            # Dual inverted action buttons (Pause Menu renders its own 3-option stack)
            if self._kind != "pause_menu":
                self._render_action_buttons(surface, mouse_pos)

            # Right wing technical serial stamp
            self._render_wing_badge(surface, accent)
        finally:
            surface.set_clip(prev_clip)

        # Crisp top & bottom 1px hairlines framing the unfolding band (#2A2F3D)
        pygame.draw.line(
            surface,
            _MODAL_HAIRLINE,
            (active_band.left, active_band.top),
            (active_band.right, active_band.top),
            width=1,
        )
        pygame.draw.line(
            surface,
            _MODAL_HAIRLINE,
            (active_band.left, active_band.bottom - 1),
            (active_band.right, active_band.bottom - 1),
            width=1,
        )

    def _render_solved_body(self, surface: pygame.Surface) -> None:
        """Draws the PUZZLE SOLVED headline and completion telemetry strip."""
        stats = self._solved_stats or SolvedStats(3, 9, 0, 0.0, 9, "MANUAL")
        x = self.band_rect.x + 56
        y = self.band_rect.y + 24

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 34)
        font_lbl = load_font("mono_bold", 10)
        font_val = load_font("mono_bold", 12)

        eyebrow = f"DEDUCTION COMPLETE // {stats.mode} PROOF VERIFIED"
        surface.blit(font_eyebrow.render(eyebrow, True, COLOR_STATUS_INNOCENT), (x, y))

        headline_surf = font_headline.render("PUZZLE SOLVED", True, COLOR_TEXT_PRIMARY)
        surface.blit(headline_surf, (x, y + 18))

        # Horizontal two-tone telemetry chips (BOARD / STEPS / TIME / CLUES)
        chips = (
            ("BOARD", f"{stats.board_size}x{stats.board_size}"),
            ("STEPS", f"{stats.steps:02d}"),
            ("TIME", format_duration(stats.elapsed_s)),
            ("CLUES", f"{stats.clues_revealed:02d}/{stats.total_cells:02d}"),
        )
        chip_x = x
        chip_y = y + 72
        chip_h = 26
        for label, value in chips:
            lbl_surf = font_lbl.render(label, True, COLOR_TEXT_SECONDARY)
            val_surf = font_val.render(value, True, COLOR_INK_DARK)
            left_w = lbl_surf.get_width() + 16
            right_w = val_surf.get_width() + 16

            left_rect = pygame.Rect(chip_x, chip_y, left_w, chip_h)
            right_rect = pygame.Rect(left_rect.right, chip_y, right_w, chip_h)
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

            surface.blit(lbl_surf, lbl_surf.get_rect(center=left_rect.center))
            surface.blit(val_surf, val_surf.get_rect(center=right_rect.center))
            chip_x = right_rect.right + 10

    def _render_load_picker_body(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws the LOAD PUZZLE header and selectable puzzle archive list."""
        x = self.band_rect.x + 56
        y = self.band_rect.y + 20

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 30)
        font_row_title = load_font("ui_bold", 13)
        font_row_meta = load_font("mono", 11)
        font_size_tag = load_font("mono_bold", 11)

        surface.blit(
            font_eyebrow.render("SYSTEM // PUZZLE ARCHIVE", True, COLOR_ACCENT_CYAN),
            (x, y),
        )
        surface.blit(
            font_headline.render("LOAD PUZZLE", True, COLOR_TEXT_PRIMARY),
            (x, y + 18),
        )

        if not self._options:
            empty_surf = font_row_meta.render(
                "NO PUZZLES REGISTERED IN ARCHIVE.",
                True,
                COLOR_TEXT_MUTED,
            )
            surface.blit(empty_surf, (x, y + 76))
            return

        for visible_idx, row_rect in enumerate(self.option_rects):
            actual_idx = self._scroll_offset + visible_idx
            if actual_idx >= len(self._options):
                break
            opt = self._options[actual_idx]
            is_selected = actual_idx == self._selected_index
            is_hovered = row_rect.collidepoint(mouse_pos)
            is_active = self._active_puzzle_id == opt.puzzle_id

            if is_selected:
                row_bg = COLOR_SURFACE_ELEVATED
                row_border = COLOR_ACCENT_CYAN
            elif is_hovered:
                row_bg = COLOR_BTN_CONTROL_HOVER
                row_border = COLOR_BORDER_STRONG
            else:
                row_bg = COLOR_SURFACE_INSPECTOR
                row_border = COLOR_SURFACE_BORDER

            pygame.draw.rect(surface, row_bg, row_rect, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(
                surface,
                row_border,
                row_rect,
                width=1,
                border_radius=CONTROL_CORNER_RADIUS,
            )

            # Size badge on left
            badge_rect = pygame.Rect(row_rect.x + 6, row_rect.y + 5, 42, row_rect.height - 10)
            badge_bg = COLOR_ACCENT_LIME if is_selected else COLOR_SURFACE_BORDER
            badge_fg = COLOR_INK_DARK if is_selected else COLOR_TEXT_PRIMARY
            pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=CONTROL_CORNER_RADIUS)
            size_surf = font_size_tag.render(f"{opt.size}x{opt.size}", True, badge_fg)
            surface.blit(size_surf, size_surf.get_rect(center=badge_rect.center))

            # Title and metadata
            title_surf = font_row_title.render(opt.title, True, COLOR_TEXT_PRIMARY)
            surface.blit(
                title_surf,
                title_surf.get_rect(midleft=(badge_rect.right + 12, row_rect.centery)),
            )

            meta_parts: list[str] = []
            if opt.subtitle:
                meta_parts.append(opt.subtitle)
            if is_active:
                meta_parts.append("ACTIVE")
            if meta_parts:
                meta_text = " // ".join(meta_parts)
                meta_color = COLOR_ACCENT_LIME if is_active else COLOR_TEXT_MUTED
                meta_surf = font_row_meta.render(meta_text, True, meta_color)
                surface.blit(
                    meta_surf,
                    meta_surf.get_rect(midright=(row_rect.right - 12, row_rect.centery)),
                )

            if is_selected:
                draw_reticle(surface, row_rect, arm=6, thickness=2, padding=1)

    def _render_pause_menu_body(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws the GAME PAUSED header and Continue / Puzzle Selector / Main Menu stack."""
        x = self.band_rect.x + 56
        y = self.band_rect.y + 22

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 32)
        font_idx = load_font("mono_bold", 11)
        font_lbl = load_font("ui_bold", 14)

        surface.blit(
            font_eyebrow.render("SYSTEM // SESSION PAUSED", True, COLOR_ACCENT_LIME),
            (x, y),
        )
        surface.blit(
            font_headline.render("GAME PAUSED", True, COLOR_TEXT_PRIMARY),
            (x, y + 18),
        )

        items: tuple[tuple[str, str, str, str], ...] = (
            ("01", "CONTINUE", "Esc", "continue"),
            ("02", "PUZZLE SELECTOR", "P", "puzzle_selector"),
            ("03", "MAIN MENU", "M", "main_menu"),
        )

        for idx, (num, label, key_lbl, action) in enumerate(items):
            if idx >= len(self.pause_rects):
                break
            rect = self.pause_rects[idx]
            is_hovered = rect.collidepoint(mouse_pos)
            is_focused = idx == self._pause_index

            if action == "continue":
                if is_focused or is_hovered:
                    bg = COLOR_ACCENT_LIME
                    border = COLOR_ACCENT_LIME
                    rail = COLOR_ACCENT_LIME
                else:
                    bg = COLOR_INVERT_BG
                    border = COLOR_INVERT_BG
                    rail = COLOR_ACCENT_LIME
                text_color = COLOR_INK_DARK
                idx_color = COLOR_INK_DARK
                key_bg = COLOR_INK_DARK
                key_fg = bg
            elif action == "puzzle_selector":
                if is_focused or is_hovered:
                    bg = COLOR_SURFACE_ELEVATED
                    border = COLOR_ACCENT_CYAN
                    rail = COLOR_ACCENT_CYAN
                    key_bg = COLOR_ACCENT_CYAN
                    key_fg = COLOR_INK_DARK
                else:
                    bg = COLOR_SURFACE_INSPECTOR
                    border = COLOR_SURFACE_BORDER
                    rail = COLOR_SURFACE_BORDER
                    key_bg = COLOR_SURFACE_BORDER
                    key_fg = COLOR_TEXT_PRIMARY
                text_color = COLOR_TEXT_PRIMARY
                idx_color = COLOR_ACCENT_CYAN if (is_focused or is_hovered) else COLOR_TEXT_MUTED
            else:
                if is_focused or is_hovered:
                    bg = COLOR_BTN_CONTROL_HOVER
                    border = COLOR_TEXT_PRIMARY
                    rail = COLOR_TEXT_PRIMARY
                    key_bg = COLOR_INVERT_BG
                    key_fg = COLOR_INK_DARK
                else:
                    bg = COLOR_SURFACE_INSPECTOR
                    border = COLOR_SURFACE_BORDER
                    rail = COLOR_SURFACE_BORDER
                    key_bg = COLOR_SURFACE_BORDER
                    key_fg = COLOR_TEXT_PRIMARY
                text_color = COLOR_TEXT_PRIMARY
                idx_color = COLOR_TEXT_PRIMARY if (is_focused or is_hovered) else COLOR_TEXT_MUTED

            pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(surface, border, rect, width=1, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(
                surface,
                rail,
                pygame.Rect(rect.left, rect.top, 4, rect.height),
                border_top_left_radius=CONTROL_CORNER_RADIUS,
                border_bottom_left_radius=CONTROL_CORNER_RADIUS,
            )

            num_surf = font_idx.render(num, True, idx_color)
            surface.blit(num_surf, num_surf.get_rect(center=(rect.left + 26, rect.centery)))

            lbl_surf = font_lbl.render(label, True, text_color)
            surface.blit(lbl_surf, lbl_surf.get_rect(midleft=(rect.left + 50, rect.centery)))

            font_key = load_font("mono_bold", 10)
            key_w = max(20, font_key.size(key_lbl)[0] + 10)
            draw_keycap(
                surface,
                (rect.right - 12 - key_w, rect.centery - 9),
                key_lbl,
                bg_color=key_bg,
                text_color=key_fg,
                height=18,
                min_width=key_w,
                padding_x=5,
                font_size=10,
            )

            if is_focused:
                draw_reticle(surface, rect, arm=7, thickness=2, padding=1)

    def _render_confirm_body(
        self,
        surface: pygame.Surface,
        eyebrow: str,
        headline: str,
        detail: str,
        accent: ColorRGB,
    ) -> None:
        """Draws a confirmation banner headline and technical detail copy."""
        x = self.band_rect.x + 56
        y = self.band_rect.y + 26
        max_w = self.stripe_wing_rect.left - x - 36

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 32)
        font_detail = load_font("mono", 12)

        surface.blit(font_eyebrow.render(eyebrow, True, accent), (x, y))
        surface.blit(font_headline.render(headline, True, COLOR_TEXT_PRIMARY), (x, y + 18))

        # Word-wrap concise detail text cleanly within the left 2/3 region
        words = detail.split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if font_detail.size(candidate)[0] <= max_w:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)

        line_y = y + 66
        for line in lines[:2]:
            surface.blit(font_detail.render(line, True, COLOR_TEXT_SECONDARY), (x, line_y))
            line_y += 18

    def _render_action_buttons(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Renders the adjacent inverted Primary (Stark White) & Secondary (Charcoal) buttons."""
        if self._kind == "puzzle_solved":
            primary_lbl, primary_key = "LOAD NEXT", "Enter"
            secondary_lbl, secondary_key = "RESTART", "R"
        elif self._kind == "load_picker":
            primary_lbl, primary_key = "LOAD SELECTED", "Enter"
            secondary_lbl, secondary_key = "CANCEL", "Esc"
        elif self._kind == "confirm_exit":
            primary_lbl, primary_key = "EXIT", "Enter"
            secondary_lbl, secondary_key = "CANCEL", "Esc"
        else:
            primary_lbl, primary_key = "RESTART", "Enter"
            secondary_lbl, secondary_key = "CANCEL", "Esc"

        def _hover_t(key: str, rect: pygame.Rect) -> float:
            if self._hover_driven:
                return ease_out_cubic(self._hover_progress[key])
            return 1.0 if rect.collidepoint(mouse_pos) else 0.0

        # Primary Stark White button (#ECEEF2 -> Acid Lime on hover)
        p_t = _hover_t("primary", self.btn_primary_rect)
        p_bg = lerp_color(COLOR_INVERT_BG, COLOR_ACCENT_LIME, p_t)
        pygame.draw.rect(surface, p_bg, self.btn_primary_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            p_bg,
            self.btn_primary_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        self._draw_button_content(
            surface,
            self.btn_primary_rect,
            label=primary_lbl,
            key_label=primary_key,
            text_color=COLOR_INK_DARK,
            key_bg=COLOR_INK_DARK,
            key_fg=p_bg,
        )

        # Secondary Charcoal button (#242834 with crisp white hover border inversion)
        s_t = _hover_t("secondary", self.btn_secondary_rect)
        s_bg = lerp_color(COLOR_BTN_CONTROL_HOVER, COLOR_SURFACE_ELEVATED, s_t)
        s_border = lerp_color(COLOR_BORDER_STRONG, COLOR_TEXT_PRIMARY, s_t)
        s_key_bg = lerp_color(COLOR_SURFACE_BORDER, COLOR_INVERT_BG, s_t)
        s_key_fg = lerp_color(COLOR_TEXT_PRIMARY, COLOR_INK_DARK, s_t)

        pygame.draw.rect(
            surface,
            s_bg,
            self.btn_secondary_rect,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            s_border,
            self.btn_secondary_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        self._draw_button_content(
            surface,
            self.btn_secondary_rect,
            label=secondary_lbl,
            key_label=secondary_key,
            text_color=COLOR_TEXT_PRIMARY,
            key_bg=s_key_bg,
            key_fg=s_key_fg,
        )

        # Compact Esc dismiss hint on Puzzle Solved so players know they can inspect the board
        if self._kind == "puzzle_solved":
            font_hint = load_font("mono", 11)
            hint_x = self.btn_secondary_rect.right + 18
            hint_cy = self.btn_secondary_rect.centery
            cap = draw_keycap(
                surface,
                (hint_x, hint_cy - 8),
                "Esc",
                bg_color=COLOR_SURFACE_ELEVATED,
                text_color=COLOR_TEXT_SECONDARY,
                border_color=COLOR_SURFACE_BORDER,
                height=16,
                min_width=24,
                padding_x=4,
                font_size=10,
            )
            lbl = font_hint.render("Inspect Board", True, COLOR_TEXT_MUTED)
            surface.blit(lbl, lbl.get_rect(midleft=(cap.right + 6, hint_cy)))

    def _draw_button_content(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        key_label: str,
        text_color: ColorRGB,
        key_bg: ColorRGB,
        key_fg: ColorRGB,
    ) -> None:
        """Centers button text alongside a compact keycap hint inside ``rect``."""
        font_btn = load_font("ui_bold", 12)
        font_key = load_font("mono_bold", 10)
        lbl_surf = font_btn.render(label, True, text_color)
        key_w = max(18, font_key.size(key_label)[0] + 8)
        gap = 8
        total_w = lbl_surf.get_width() + gap + key_w
        start_x = rect.centerx - total_w // 2

        lbl_rect = lbl_surf.get_rect(midleft=(start_x, rect.centery))
        surface.blit(lbl_surf, lbl_rect)
        draw_keycap(
            surface,
            (lbl_rect.right + gap + key_w // 2, rect.centery),
            key_label,
            bg_color=key_bg,
            text_color=key_fg,
            height=18,
            min_width=key_w,
            padding_x=4,
            font_size=10,
            center=True,
        )

    def _render_wing_badge(self, surface: pygame.Surface, accent: ColorRGB) -> None:
        """Draws a subtle Marathon-inspired serial block on the diagonal-stripe right wing."""
        wing = self.stripe_wing_rect
        if wing.width < 120:
            return
        font_code = load_font("mono_bold", 11)
        font_sub = load_font("mono", 10)

        code_map: dict[OverlayKind, tuple[str, str]] = {
            "puzzle_solved": ("STATUS // VERIFIED", "KB CONSISTENCY: 100%"),
            "load_picker": ("ARCHIVE // SELECT", "USE [UP/DOWN] + [ENTER]"),
            "pause_menu": ("STATUS // PAUSED", "SESSION SUSPENDED"),
            "confirm_exit": ("SIGNAL // HALT", "CONFIRM TERMINATION"),
            "confirm_restart": ("SIGNAL // FLUSH", "RESTORE INITIAL KB"),
        }
        assert self._kind is not None
        top_text, sub_text = code_map[self._kind]

        badge_w = min(220, wing.width - 40)
        badge_h = 54
        badge_rect = pygame.Rect(0, 0, badge_w, badge_h)
        badge_rect.center = wing.center

        pygame.draw.rect(surface, COLOR_BG, badge_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            badge_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            accent,
            pygame.Rect(badge_rect.x + 10, badge_rect.y + 13, 5, 5),
        )
        surface.blit(
            font_code.render(top_text, True, COLOR_TEXT_PRIMARY),
            (badge_rect.x + 22, badge_rect.y + 10),
        )
        surface.blit(
            font_sub.render(sub_text, True, COLOR_TEXT_MUTED),
            (badge_rect.x + 22, badge_rect.y + 30),
        )
