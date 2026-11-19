"""Full-viewport Graphic Realism Puzzle Selector screen (DESIGN.md §5.6, §6).

Shown after pressing ``START`` on the Main Menu. Displays all puzzle archives discovered
from ``Source/griductive/core/puzzles/`` with:
- Tactile selectable puzzle rows with size badges, active markers, and ``120 ms`` 4-corner
  bracket reticle lock-on snap.
- Right-wing diagonal matte stripes + floating Obsidian Dossier previewing the chosen
  puzzle's public grid dimensions (``N x N`` wireframe — strict Boundary 4, zero leaks).
- Complete deterministic 60 FPS animation suite:
  - Staggered cascade entrance for archive cards and expanding Electric Cyan hairline.
  - Optical cyan scanline sweep across the wireframe and telemetry flash on sector change.
  - Smooth 70 ms hover blends, tactile pointer press recoil, and 180 ms confirm perimeter pulse.
  - Ambient telemetry: 1.8 s breathing status pips and 3.0 s calm wireframe radar sweep.
- Hero Acid Lime ``DEPLOY [Enter]`` and secondary Charcoal ``BACK [Esc]`` action controls.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import pygame

from griductive.gui.fx import (
    AUTO_SOLVE_TICK_S,
    BUTTON_PRESS_PULSE_DURATION_S,
    CLUE_BREATHE_PERIOD_S,
    CLUE_SCAN_DURATION_S,
    HOVER_DURATION_S,
    RETICLE_SNAP_DURATION_S,
    SELECTOR_INTRO_DURATION_S,
    breathing_alpha,
    ease_out_cubic,
    ease_out_expo,
    lerp,
    lerp_color,
    lerp_rect,
    step_towards,
    sub_progress,
)
from griductive.gui.overlays import PuzzleOption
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
    COLOR_BTN_CONTROL_HOVER,
    COLOR_CARD_BACK,
    COLOR_FOOTER_BG,
    COLOR_GRID_CROSSHAIR,
    COLOR_HEADER_BG,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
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

SelectorAction = Literal["deploy", "back", "select_option"]

_TOP_BAR_HEIGHT = 48
_RIGHT_WING_WIDTH = 400
_MAX_VISIBLE_ROWS = 5
_RETICLE_START_PADDING = 6
_RETICLE_END_PADDING = 2
_RADAR_CYCLE_S = 3.0  # 3.0 s calm wireframe radar sweep cadence
_TELEMETRY_FLASH_DURATION_S = 0.120  # 120 ms flash on sector switch


def _blit_alpha(
    target: pygame.Surface,
    surf: pygame.Surface,
    pos: tuple[int, int] | pygame.Rect,
    alpha: int,
) -> None:
    """Blits ``surf`` onto ``target`` with optional alpha modulation (fast-path at 255)."""
    if alpha <= 0:
        return
    if alpha >= 255:
        target.blit(surf, pos)
        return
    copy = surf.copy()
    copy.set_alpha(alpha)
    target.blit(copy, pos)


class PuzzleSelectorMenu:
    """Full-viewport tactical puzzle archive browser shown between Main Menu and gameplay."""

    def __init__(
        self,
        viewport: pygame.Rect,
        options: Sequence[PuzzleOption] = (),
        active_puzzle_id: str | None = None,
        *,
        skip_intro: bool = False,
    ) -> None:
        self.viewport = viewport.copy()
        self._options: tuple[PuzzleOption, ...] = tuple(options)
        self._active_puzzle_id: str | None = active_puzzle_id
        self._selected_index: int = 0
        self._scroll_offset: int = 0

        self._intro_seen: bool = bool(skip_intro)
        self._intro_progress: float = 1.0 if skip_intro else 0.0
        self._hover_progress: dict[str, float] = {"deploy": 0.0, "back": 0.0}
        self._row_hover_progress: dict[int, float] = {}
        self._hover_driven: bool = False
        self._loader_clock_s: float = 0.0
        self._loader_phase: int = 0
        self._ambient_clock_s: float = 0.0

        # Sector transition & wireframe optical scanline
        self._schematic_scan_progress: float = 1.0
        self._telemetry_flash_progress: float = 1.0

        # Tactile pointer press recoil & confirm pulse
        self._pressed_action: str | None = None
        self._click_pulse_target: str | None = None
        self._click_pulse_progress: float = 1.0

        # 120 ms selection reticle snap state across puzzle rows
        self._reticle_from_rect: pygame.Rect | None = None
        self._reticle_to_rect: pygame.Rect | None = None
        self._reticle_progress: float = 1.0

        # Structural layout rects
        self.top_bar_rect = pygame.Rect(0, 0, 0, 0)
        self.bottom_bar_rect = pygame.Rect(0, 0, 0, 0)
        self.left_stage_rect = pygame.Rect(0, 0, 0, 0)
        self.right_wing_rect = pygame.Rect(0, 0, 0, 0)
        self.dossier_card_rect = pygame.Rect(0, 0, 0, 0)
        self.schematic_rect = pygame.Rect(0, 0, 0, 0)
        self.row_rects: list[pygame.Rect] = []
        self.btn_deploy_rect = pygame.Rect(0, 0, 0, 0)
        self.btn_back_rect = pygame.Rect(0, 0, 0, 0)

        self.set_options(options, active_puzzle_id=active_puzzle_id)

    def set_options(
        self,
        options: Sequence[PuzzleOption],
        active_puzzle_id: str | None = None,
    ) -> None:
        """Updates the selectable puzzle catalog and recalculates row rects."""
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
        self._recalculate_layout()
        self._sync_reticle_immediate()

    def _recalculate_layout(self) -> None:
        """Computes crisp Swiss-grid geometry for the selector viewport."""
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

        # Right-wing floating Obsidian Dossier preview card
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

        # Left stage selectable puzzle rows
        list_x = self.left_stage_rect.left + 64
        list_y = self.left_stage_rect.top + 148
        list_w = max(300, self.left_stage_rect.width - 128)
        row_h = 62
        row_gap = 10

        self.row_rects = []
        visible_count = min(_MAX_VISIBLE_ROWS, len(self._options))
        for idx in range(visible_count):
            ry = list_y + idx * (row_h + row_gap)
            self.row_rects.append(pygame.Rect(list_x, ry, list_w, row_h))

        # Bottom action controls: DEPLOY [Enter] & BACK [Esc]
        btn_y = self.left_stage_rect.bottom - 88
        btn_h = 48
        self.btn_deploy_rect = pygame.Rect(list_x, btn_y, 232, btn_h)
        self.btn_back_rect = pygame.Rect(self.btn_deploy_rect.right + 12, btn_y, 164, btn_h)

    def _clamp_scroll(self) -> None:
        if not self._options:
            self._selected_index = 0
            self._scroll_offset = 0
            return
        self._selected_index = max(0, min(len(self._options) - 1, self._selected_index))
        if self._selected_index < self._scroll_offset:
            self._scroll_offset = self._selected_index
        elif self._selected_index >= self._scroll_offset + _MAX_VISIBLE_ROWS:
            self._scroll_offset = self._selected_index - _MAX_VISIBLE_ROWS + 1

    def _selected_row_rect(self) -> pygame.Rect | None:
        if not self.row_rects:
            return None
        visible_idx = self._selected_index - self._scroll_offset
        if 0 <= visible_idx < len(self.row_rects):
            return self.row_rects[visible_idx]
        return None

    def _sync_reticle_immediate(self) -> None:
        row_rect = self._selected_row_rect()
        if row_rect is None:
            self._reticle_from_rect = None
            self._reticle_to_rect = None
        else:
            self._reticle_from_rect = row_rect.copy()
            self._reticle_to_rect = row_rect.copy()
        self._reticle_progress = 1.0

    @property
    def options(self) -> tuple[PuzzleOption, ...]:
        """Returns registered ``PuzzleOption`` archive entries."""
        return self._options

    @property
    def selected_index(self) -> int:
        """Index of the currently highlighted puzzle entry."""
        return self._selected_index

    @property
    def selected_option(self) -> PuzzleOption | None:
        """Returns the currently highlighted ``PuzzleOption``, if any."""
        if 0 <= self._selected_index < len(self._options):
            return self._options[self._selected_index]
        return None

    @property
    def intro_progress(self) -> float:
        """Normalized entry animation progress ``0.0 -> 1.0`` (450 ms)."""
        return self._intro_progress

    @property
    def intro_seen(self) -> bool:
        """Returns True once the selector entrance cascade has played in this session."""
        return self._intro_seen

    def mark_intro_seen(self) -> None:
        """Marks the selector entrance cascade as seen for the remainder of this session."""
        self._intro_seen = True

    @property
    def schematic_scan_progress(self) -> float:
        """Progress of the optical cyan scanline sweep across the wireframe (0.0 -> 1.0)."""
        return self._schematic_scan_progress

    @property
    def telemetry_flash_progress(self) -> float:
        """Progress of the telemetry specs flash on sector switch (0.0 -> 1.0)."""
        return self._telemetry_flash_progress

    @property
    def click_pulse_progress(self) -> float:
        """Progress of the active click/confirm perimeter pulse (0.0 -> 1.0)."""
        return self._click_pulse_progress

    @property
    def pressed_action(self) -> str | None:
        """Action or row currently depressed by pointer down."""
        return self._pressed_action

    def is_animating(self) -> bool:
        """Returns True if any selector animation is actively running."""
        return (
            self._intro_progress < 1.0
            or self._reticle_progress < 1.0
            or self._schematic_scan_progress < 1.0
            or self._telemetry_flash_progress < 1.0
            or self._click_pulse_progress < 1.0
        )

    def is_reticle_snapping(self) -> bool:
        """Returns True while the 120 ms selection reticle is snapping to a new row."""
        return self._reticle_progress < 1.0

    def hover_progress(self, key: str) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'deploy'`` or ``'back'``."""
        return self._hover_progress.get(key, 0.0)

    def row_hover_progress(self, index: int) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for sector entry ``index``."""
        return self._row_hover_progress.get(index, 0.0)

    def current_stripe_offset(self) -> int:
        """Returns diagonal stripe intro slide offset ``16px -> 0px``."""
        return int(round(lerp(16.0, 0.0, ease_out_expo(self._intro_progress))))

    def get_reticle_state(self) -> tuple[pygame.Rect | None, int, float]:
        """Returns ``(current_rect, padding_px, progress)`` for the row selection reticle."""
        target = self._selected_row_rect()
        if target is None:
            return None, _RETICLE_END_PADDING, 1.0
        is_pressed = self._pressed_action == f"row_{self._selected_index}"
        end_pad = 0 if is_pressed else _RETICLE_END_PADDING
        if self._reticle_from_rect is None or self._reticle_to_rect is None:
            return target.copy(), end_pad, 1.0

        eased = ease_out_expo(self._reticle_progress)
        rect = lerp_rect(self._reticle_from_rect, self._reticle_to_rect, eased)
        pad = int(round(lerp(float(_RETICLE_START_PADDING), float(end_pad), eased)))
        return rect, pad, self._reticle_progress

    def trigger_click_feedback(self, target: str) -> None:
        """Triggers the crisp 180 ms optical click/confirm perimeter pulse on ``target``."""
        self._click_pulse_target = target
        self._click_pulse_progress = 0.0

    def reset(
        self,
        active_puzzle_id: str | None = None,
        *,
        replay_intro: bool = False,
    ) -> None:
        """Restores selector state; only replays the intro cascade when unseen or forced."""
        if active_puzzle_id is not None:
            self._active_puzzle_id = active_puzzle_id
            for idx, opt in enumerate(self._options):
                if opt.puzzle_id == active_puzzle_id:
                    self._selected_index = idx
                    break
        self._clamp_scroll()
        self._recalculate_layout()
        if replay_intro:
            self._intro_seen = False
            self._intro_progress = 0.0
        else:
            self._intro_progress = 1.0 if self._intro_seen else 0.0
        self._hover_progress = {"deploy": 0.0, "back": 0.0}
        self._row_hover_progress.clear()
        self._hover_driven = False
        self._schematic_scan_progress = 0.0
        self._telemetry_flash_progress = 0.0
        self._pressed_action = None
        self._click_pulse_target = None
        self._click_pulse_progress = 1.0
        self._sync_reticle_immediate()

    def select_index(self, index: int) -> PuzzleOption | None:
        """Selects puzzle entry ``index`` (clamped) and triggers ``120 ms`` reticle snap."""
        if not self._options:
            return None
        clamped = max(0, min(len(self._options) - 1, int(index)))
        if clamped != self._selected_index:
            prev_rect, _, _ = self.get_reticle_state()
            self._selected_index = clamped
            self._clamp_scroll()
            target_rect = self._selected_row_rect()
            if prev_rect is not None and target_rect is not None:
                self._reticle_from_rect = prev_rect
                self._reticle_to_rect = target_rect.copy()
                self._reticle_progress = 0.0
            else:
                self._sync_reticle_immediate()
            # Trigger optical scanline sweep and telemetry flash on sector switch
            self._schematic_scan_progress = 0.0
            self._telemetry_flash_progress = 0.0
        return self.selected_option

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
    ) -> None:
        """Deterministically advances entry wipe, reticle snap, hover blends, and loader clock."""
        elapsed = max(0.0, float(dt))

        if self._intro_progress < 1.0:
            self._intro_progress = min(
                1.0,
                self._intro_progress + (elapsed / SELECTOR_INTRO_DURATION_S),
            )
            if self._intro_progress >= 1.0:
                self.mark_intro_seen()

        if self._reticle_progress < 1.0:
            self._reticle_progress = min(
                1.0,
                self._reticle_progress + (elapsed / RETICLE_SNAP_DURATION_S),
            )

        if self._schematic_scan_progress < 1.0:
            self._schematic_scan_progress = min(
                1.0,
                self._schematic_scan_progress + (elapsed / CLUE_SCAN_DURATION_S),
            )

        if self._telemetry_flash_progress < 1.0:
            self._telemetry_flash_progress = min(
                1.0,
                self._telemetry_flash_progress + (elapsed / _TELEMETRY_FLASH_DURATION_S),
            )

        if self._click_pulse_progress < 1.0:
            self._click_pulse_progress = min(
                1.0,
                self._click_pulse_progress + (elapsed / BUTTON_PRESS_PULSE_DURATION_S),
            )

        self._ambient_clock_s += elapsed

        self._loader_clock_s += elapsed
        if AUTO_SOLVE_TICK_S > 0.0 and self._loader_clock_s >= AUTO_SOLVE_TICK_S:
            ticks = int(self._loader_clock_s // AUTO_SOLVE_TICK_S)
            self._loader_clock_s -= ticks * AUTO_SOLVE_TICK_S
            self._loader_phase = (self._loader_phase + ticks) % 64

        if mouse_pos is not None:
            self._hover_driven = True
            hover_step = elapsed / HOVER_DURATION_S if HOVER_DURATION_S > 0 else 1.0
            targets = {
                "deploy": 1.0 if self.btn_deploy_rect.collidepoint(mouse_pos) else 0.0,
                "back": 1.0 if self.btn_back_rect.collidepoint(mouse_pos) else 0.0,
            }
            for key, target in targets.items():
                self._hover_progress[key] = step_towards(
                    self._hover_progress[key],
                    target,
                    hover_step,
                )

            # Per-row hover interpolation
            for visible_idx, row_rect in enumerate(self.row_rects):
                actual_idx = self._scroll_offset + visible_idx
                if actual_idx < len(self._options):
                    row_target = 1.0 if row_rect.collidepoint(mouse_pos) else 0.0
                    curr = self._row_hover_progress.get(actual_idx, 0.0)
                    self._row_hover_progress[actual_idx] = step_towards(
                        curr,
                        row_target,
                        hover_step,
                    )

    def finish_animations(self) -> None:
        """Immediately completes all active selector animations."""
        self._intro_progress = 1.0
        self.mark_intro_seen()
        self._sync_reticle_immediate()
        self._schematic_scan_progress = 1.0
        self._telemetry_flash_progress = 1.0
        self._click_pulse_progress = 1.0
        self._click_pulse_target = None
        self._pressed_action = None
        self._hover_progress = {"deploy": 0.0, "back": 0.0}
        self._row_hover_progress.clear()
        self._hover_driven = False

    def handle_mouse_down(self, pos: tuple[int, int]) -> None:
        """Records pointer depression for tactile recoil on rows, DEPLOY, or BACK."""
        if self.btn_deploy_rect.collidepoint(pos):
            self._pressed_action = "deploy"
            return
        if self.btn_back_rect.collidepoint(pos):
            self._pressed_action = "back"
            return
        for visible_idx, rect in enumerate(self.row_rects):
            if rect.collidepoint(pos):
                actual_idx = self._scroll_offset + visible_idx
                if actual_idx < len(self._options):
                    self._pressed_action = f"row_{actual_idx}"
                    return
        self._pressed_action = None

    def handle_mouse_up(self, pos: tuple[int, int]) -> SelectorAction | None:
        """Processes mouse release with tactile confirm pulse and action dispatch."""
        pressed = self._pressed_action
        self._pressed_action = None
        if pressed is None:
            return None

        if pressed == "deploy" and self.btn_deploy_rect.collidepoint(pos):
            if self._options:
                self.trigger_click_feedback("deploy")
                return "deploy"
            return None

        if pressed == "back" and self.btn_back_rect.collidepoint(pos):
            self.trigger_click_feedback("back")
            return "back"

        if pressed.startswith("row_"):
            for visible_idx, rect in enumerate(self.row_rects):
                if rect.collidepoint(pos):
                    actual_idx = self._scroll_offset + visible_idx
                    if f"row_{actual_idx}" == pressed and actual_idx < len(self._options):
                        if actual_idx == self._selected_index:
                            self.trigger_click_feedback("deploy")
                            return "deploy"
                        self.select_index(actual_idx)
                        return "select_option"
        return None

    def handle_click(self, pos: tuple[int, int]) -> SelectorAction | None:
        """Processes left-mouse clicks on puzzle rows, DEPLOY, and BACK."""
        for visible_idx, rect in enumerate(self.row_rects):
            if rect.collidepoint(pos):
                actual_idx = self._scroll_offset + visible_idx
                if actual_idx < len(self._options):
                    if actual_idx == self._selected_index:
                        self.trigger_click_feedback("deploy")
                        return "deploy"
                    self.select_index(actual_idx)
                    return "select_option"

        if self.btn_deploy_rect.collidepoint(pos):
            if self._options:
                self.trigger_click_feedback("deploy")
                return "deploy"
            return None
        if self.btn_back_rect.collidepoint(pos):
            self.trigger_click_feedback("back")
            return "back"
        return None

    def handle_key(self, key: int) -> SelectorAction | None:
        """Processes keyboard navigation (↑/↓, W/S, Enter/Space, Esc)."""
        if key == pygame.K_ESCAPE:
            self.trigger_click_feedback("back")
            return "back"
        if key in (pygame.K_UP, pygame.K_w):
            if self._options:
                self.select_index(self._selected_index - 1)
                return "select_option"
            return None
        if key in (pygame.K_DOWN, pygame.K_s):
            if self._options:
                self.select_index(self._selected_index + 1)
                return "select_option"
            return None
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if self._options:
                self.trigger_click_feedback("deploy")
                return "deploy"
            return None
        return None

    def render(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int] = (0, 0),
    ) -> None:
        """Renders the full-viewport Graphic Realism Puzzle Selector."""
        surface.fill(COLOR_BG)
        self._render_top_bar(surface)
        self._render_bottom_bar(surface)
        self._render_right_wing(surface)
        self._render_left_stage(surface, mouse_pos=mouse_pos)

    def _render_top_bar(self, surface: pygame.Surface) -> None:
        """Draws the 48px matte obsidian top header strip."""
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
        pip_alpha = breathing_alpha(
            self._ambient_clock_s,
            period_s=CLUE_BREATHE_PERIOD_S,
            min_alpha=160,
            max_alpha=255,
        )
        pip_surf = pygame.Surface((6, 6), pygame.SRCALPHA)
        pip_surf.fill((*COLOR_ACCENT_CYAN, pip_alpha))
        surface.blit(pip_surf, (bar.left + 28, cy - 3))

        font_mono_bold = load_font("mono_bold", 11)
        font_mono = load_font("mono", 11)

        id_surf = font_mono_bold.render("GRIDUCTIVE // ARCHIVE", True, COLOR_TEXT_PRIMARY)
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
        mode_surf = font_mono.render("PUZZLE SELECTOR", True, COLOR_TEXT_MUTED)
        surface.blit(mode_surf, mode_surf.get_rect(midleft=(sep_x + 16, cy)))

        count_text = f"{len(self._options):02d} SECTORS INDEXED"
        count_surf = font_mono_bold.render(count_text, True, COLOR_TEXT_PRIMARY)
        count_rect = count_surf.get_rect(midright=(bar.right - 28, cy))
        surface.blit(count_surf, count_rect)

        draw_pixel_loader(
            surface,
            (count_rect.left - 24, cy),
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
        """Draws header typography, scrollable puzzle rows, selection reticle, and buttons."""
        stage = self.left_stage_rect
        draw_crosshairs(surface, stage, inset=18, size=12, color=COLOR_GRID_CROSSHAIR)

        t_head = ease_out_cubic(sub_progress(self._intro_progress, 0.00, 0.35))
        slide_x = int(round(lerp(-24.0, 0.0, t_head)))
        x = stage.left + 64 + slide_x
        top = stage.top

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 34)
        font_sub = load_font("serif", 18)

        head_alpha = int(round(255 * t_head))
        _blit_alpha(
            surface,
            font_eyebrow.render("SYSTEM // SECTOR ARCHIVE", True, COLOR_ACCENT_CYAN),
            (x, top + 34),
            head_alpha,
        )
        _blit_alpha(
            surface,
            font_headline.render("SELECT PUZZLE", True, COLOR_TEXT_PRIMARY),
            (x, top + 54),
            head_alpha,
        )
        _blit_alpha(
            surface,
            font_sub.render("Choose a deduction sector to deploy.", True, COLOR_TEXT_SECONDARY),
            (x, top + 98),
            head_alpha,
        )

        # Structural 1px hairline below header with expanding Electric Cyan accent rail
        div_y = top + 132
        t_line = ease_out_cubic(sub_progress(self._intro_progress, 0.08, 0.45))
        if t_line > 0.0:
            full_w = float(stage.width - 128)
            line_w = int(round(lerp(0.0, full_w, t_line)))
            if line_w > 0:
                pygame.draw.line(
                    surface,
                    COLOR_SURFACE_BORDER,
                    (stage.left + 64, div_y),
                    (stage.left + 64 + line_w, div_y),
                    width=1,
                )
            cyan_w = int(round(lerp(0.0, 42.0, t_line)))
            if cyan_w > 0:
                pygame.draw.line(
                    surface,
                    COLOR_ACCENT_CYAN,
                    (stage.left + 64, div_y),
                    (stage.left + 64 + cyan_w, div_y),
                    width=2,
                )

        if not self._options:
            font_empty = load_font("mono", 12)
            empty_surf = font_empty.render(
                "NO PUZZLE ARCHIVES FOUND IN PUZZLES DIRECTORY.",
                True,
                COLOR_TEXT_MUTED,
            )
            _blit_alpha(surface, empty_surf, (stage.left + 64, top + 180), head_alpha)
        else:
            self._render_puzzle_rows(surface, mouse_pos=mouse_pos)

        # Action buttons: DEPLOY [Enter] & BACK [Esc]
        self._render_action_buttons(surface, mouse_pos=mouse_pos)

    def _paint_row(
        self,
        surface: pygame.Surface,
        row_rect: pygame.Rect,
        actual_idx: int,
        opt: PuzzleOption,
        *,
        is_selected: bool,
        is_active: bool,
    ) -> None:
        """Paints a single puzzle archive card onto surface (supports local or screen surface)."""
        font_idx = load_font("mono_bold", 11)
        font_size = load_font("mono_bold", 11)
        font_title = load_font("ui_bold", 15)
        font_sub = load_font("mono", 10)

        h_t = ease_out_cubic(self._row_hover_progress.get(actual_idx, 0.0))
        if is_selected:
            bg = lerp_color(COLOR_SURFACE_ELEVATED, COLOR_BTN_CONTROL_HOVER, h_t * 0.5)
            border = COLOR_ACCENT_LIME
            rail = COLOR_ACCENT_LIME
        else:
            bg = lerp_color(COLOR_SURFACE_INSPECTOR, COLOR_BTN_CONTROL_HOVER, h_t)
            border = lerp_color(COLOR_SURFACE_BORDER, COLOR_BORDER_STRONG, h_t)
            rail = lerp_color(COLOR_SURFACE_BORDER, COLOR_BORDER_STRONG, h_t)

        pygame.draw.rect(surface, bg, row_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            border,
            row_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            rail,
            pygame.Rect(row_rect.left, row_rect.top, 4, row_rect.height),
            border_top_left_radius=CONTROL_CORNER_RADIUS,
            border_bottom_left_radius=CONTROL_CORNER_RADIUS,
        )

        # Row index ("01", "02", ...)
        idx_color = COLOR_ACCENT_LIME if is_selected else COLOR_TEXT_MUTED
        idx_surf = font_idx.render(f"{actual_idx + 1:02d}", True, idx_color)
        surface.blit(
            idx_surf,
            idx_surf.get_rect(center=(row_rect.left + 26, row_rect.centery)),
        )

        # Grid size badge ("3x3", "4x4")
        badge_rect = pygame.Rect(row_rect.left + 48, row_rect.centery - 13, 46, 26)
        badge_bg = COLOR_ACCENT_LIME if is_selected else COLOR_SURFACE_BORDER
        badge_fg = COLOR_INK_DARK if is_selected else COLOR_TEXT_PRIMARY
        pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=CONTROL_CORNER_RADIUS)
        size_surf = font_size.render(f"{opt.size}x{opt.size}", True, badge_fg)
        surface.blit(size_surf, size_surf.get_rect(center=badge_rect.center))

        # Title & subtitle metadata
        text_x = badge_rect.right + 16
        title_surf = font_title.render(opt.title, True, COLOR_TEXT_PRIMARY)
        surface.blit(title_surf, (text_x, row_rect.top + 12))

        sub_text = opt.subtitle or f"{opt.size * opt.size} CELLS"
        sub_surf = font_sub.render(sub_text, True, COLOR_TEXT_SECONDARY)
        surface.blit(sub_surf, (text_x, row_rect.top + 36))

        # Right status tag with subtle ambient breathing if active
        status_text = "ACTIVE" if is_active else ("SELECTED" if is_selected else "READY")
        if is_active:
            a = breathing_alpha(
                self._ambient_clock_s,
                period_s=CLUE_BREATHE_PERIOD_S,
                min_alpha=170,
                max_alpha=255,
            )
            status_color = lerp_color(COLOR_SURFACE_BORDER, COLOR_ACCENT_LIME, a / 255.0)
        elif is_selected:
            status_color = COLOR_ACCENT_CYAN
        else:
            status_color = COLOR_TEXT_MUTED

        st_surf = font_idx.render(status_text, True, status_color)
        st_rect = st_surf.get_rect(midright=(row_rect.right - 16, row_rect.centery))
        surface.blit(st_surf, st_rect)

    def _render_puzzle_rows(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws visible selectable puzzle archive cards and the animated selection reticle."""
        for visible_idx, base_rect in enumerate(self.row_rects):
            actual_idx = self._scroll_offset + visible_idx
            if actual_idx >= len(self._options):
                break

            r_start = 0.10 + visible_idx * 0.08
            r_end = min(1.0, r_start + 0.32)
            raw_t = sub_progress(self._intro_progress, r_start, r_end)
            if raw_t <= 0.0:
                continue

            row_t = ease_out_cubic(raw_t)
            row_slide_x = int(round(lerp(-32.0, 0.0, row_t)))
            row_rect = base_rect.move(row_slide_x, 0)

            # Pointer press recoil on row
            if self._pressed_action == f"row_{actual_idx}":
                row_rect = row_rect.move(0, 1)

            opt = self._options[actual_idx]
            is_selected = actual_idx == self._selected_index
            is_active = self._active_puzzle_id == opt.puzzle_id

            if row_t < 1.0:
                local_surf = pygame.Surface(row_rect.size, pygame.SRCALPHA)
                local_rect = pygame.Rect(0, 0, row_rect.width, row_rect.height)
                self._paint_row(
                    local_surf,
                    local_rect,
                    actual_idx,
                    opt,
                    is_selected=is_selected,
                    is_active=is_active,
                )
                local_surf.set_alpha(int(round(255 * row_t)))
                surface.blit(local_surf, row_rect.topleft)
            else:
                self._paint_row(
                    surface,
                    row_rect,
                    actual_idx,
                    opt,
                    is_selected=is_selected,
                    is_active=is_active,
                )

        # Scroll hint when archive exceeds visible window
        if len(self._options) > _MAX_VISIBLE_ROWS:
            hint_raw_t = sub_progress(self._intro_progress, 0.35, 0.80)
            if hint_raw_t > 0.0:
                font_hint = load_font("mono", 10)
                showing = (
                    f"SHOWING {self._scroll_offset + 1}-"
                    f"{min(len(self._options), self._scroll_offset + _MAX_VISIBLE_ROWS)}"
                    f" OF {len(self._options)}"
                )
                hint_surf = font_hint.render(showing, True, COLOR_TEXT_MUTED)
                hint_alpha = int(round(255 * ease_out_cubic(hint_raw_t)))
                _blit_alpha(
                    surface,
                    hint_surf,
                    (self.row_rects[0].left, self.row_rects[-1].bottom + 8),
                    hint_alpha,
                )

        # Animated 4-corner stark white bracket reticle around selected row
        reticle_rect, reticle_pad, _ = self.get_reticle_state()
        if reticle_rect is not None:
            sel_vis_idx = self._selected_index - self._scroll_offset
            if 0 <= sel_vis_idx < len(self.row_rects):
                r_start = 0.10 + sel_vis_idx * 0.08
                r_end = min(1.0, r_start + 0.32)
                row_raw_t = sub_progress(self._intro_progress, r_start, r_end)
                if row_raw_t > 0.0:
                    row_t = ease_out_cubic(row_raw_t)
                    cur_slide = int(round(lerp(-32.0, 0.0, row_t)))
                    recoil_dy = 1 if self._pressed_action == f"row_{self._selected_index}" else 0
                    reticle_draw_rect = reticle_rect.move(cur_slide, recoil_dy)
                    if row_t < 1.0:
                        ret_pad = reticle_pad + 8
                        ret_w = reticle_draw_rect.width + ret_pad * 2 + 8
                        ret_h = reticle_draw_rect.height + ret_pad * 2 + 8
                        ret_surf = pygame.Surface((ret_w, ret_h), pygame.SRCALPHA)
                        local_ret = pygame.Rect(
                            ret_pad + 4,
                            ret_pad + 4,
                            reticle_draw_rect.width,
                            reticle_draw_rect.height,
                        )
                        draw_reticle(
                            ret_surf,
                            local_ret,
                            arm=9,
                            thickness=2,
                            padding=reticle_pad,
                        )
                        ret_surf.set_alpha(int(round(255 * row_t)))
                        surface.blit(
                            ret_surf,
                            (
                                reticle_draw_rect.left - ret_pad - 4,
                                reticle_draw_rect.top - ret_pad - 4,
                            ),
                        )
                    else:
                        draw_reticle(
                            surface,
                            reticle_draw_rect,
                            arm=9,
                            thickness=2,
                            padding=reticle_pad,
                        )

    def _render_action_buttons(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws hero Acid Lime DEPLOY button and secondary Charcoal BACK button."""
        btn_raw_t = sub_progress(self._intro_progress, 0.40, 0.85)
        if btn_raw_t <= 0.0:
            return

        btn_t = ease_out_cubic(btn_raw_t)
        btn_slide_y = int(round(lerp(24.0, 0.0, btn_t)))
        deploy_rect = self.btn_deploy_rect.move(0, btn_slide_y)
        back_rect = self.btn_back_rect.move(0, btn_slide_y)

        if self._pressed_action == "deploy":
            deploy_rect = deploy_rect.move(0, 1)
        if self._pressed_action == "back":
            back_rect = back_rect.move(0, 1)

        def _hover_t(key: str, rect: pygame.Rect) -> float:
            if self._hover_driven:
                return ease_out_cubic(self._hover_progress[key])
            return 1.0 if rect.collidepoint(mouse_pos) else 0.0

        # DEPLOY [Enter] (Hero Acid Lime CTA)
        d_t = _hover_t("deploy", self.btn_deploy_rect)
        d_bg = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, d_t)

        def _paint_deploy(target_surf: pygame.Surface, target_rect: pygame.Rect) -> None:
            pygame.draw.rect(target_surf, d_bg, target_rect, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(
                target_surf,
                d_bg,
                target_rect,
                width=1,
                border_radius=CONTROL_CORNER_RADIUS,
            )
            self._draw_button_content(
                target_surf,
                target_rect,
                label="DEPLOY",
                key_label="Enter",
                text_color=COLOR_INK_DARK,
                key_bg=COLOR_INK_DARK,
                key_fg=d_bg,
            )

        # BACK [Esc] (Secondary Charcoal button with crisp white hover inversion)
        b_t = _hover_t("back", self.btn_back_rect)
        b_bg = lerp_color(COLOR_SURFACE_ELEVATED, COLOR_BTN_CONTROL_HOVER, b_t)
        b_border = lerp_color(COLOR_BORDER_STRONG, COLOR_TEXT_PRIMARY, b_t)
        b_key_bg = lerp_color(COLOR_SURFACE_BORDER, COLOR_INVERT_BG, b_t)
        b_key_fg = lerp_color(COLOR_TEXT_PRIMARY, COLOR_INK_DARK, b_t)

        def _paint_back(target_surf: pygame.Surface, target_rect: pygame.Rect) -> None:
            pygame.draw.rect(target_surf, b_bg, target_rect, border_radius=CONTROL_CORNER_RADIUS)
            pygame.draw.rect(
                target_surf,
                b_border,
                target_rect,
                width=1,
                border_radius=CONTROL_CORNER_RADIUS,
            )
            self._draw_button_content(
                target_surf,
                target_rect,
                label="BACK",
                key_label="Esc",
                text_color=COLOR_TEXT_PRIMARY,
                key_bg=b_key_bg,
                key_fg=b_key_fg,
            )

        if btn_t < 1.0:
            alpha = int(round(255 * btn_t))
            for b_rect, paint_fn in ((deploy_rect, _paint_deploy), (back_rect, _paint_back)):
                btn_surf = pygame.Surface(b_rect.size, pygame.SRCALPHA)
                paint_fn(btn_surf, pygame.Rect(0, 0, b_rect.width, b_rect.height))
                btn_surf.set_alpha(alpha)
                surface.blit(btn_surf, b_rect.topleft)
        else:
            _paint_deploy(surface, deploy_rect)
            _paint_back(surface, back_rect)

        # 180 ms expanding click/confirm perimeter pulse
        if self._click_pulse_progress < 1.0 and self._click_pulse_target in ("deploy", "back"):
            pulse_t = ease_out_cubic(self._click_pulse_progress)
            pulse_expand = int(round(lerp(0.0, 8.0, pulse_t)))
            pulse_alpha = int(round(lerp(255.0, 0.0, pulse_t)))
            if pulse_alpha > 0:
                is_deploy = self._click_pulse_target == "deploy"
                p_rect_base = deploy_rect if is_deploy else back_rect
                pulse_color = COLOR_ACCENT_LIME if is_deploy else COLOR_TEXT_PRIMARY
                p_rect = p_rect_base.inflate(pulse_expand * 2, pulse_expand * 2)
                pulse_surf = pygame.Surface(p_rect.size, pygame.SRCALPHA)
                pygame.draw.rect(
                    pulse_surf,
                    (*pulse_color, pulse_alpha),
                    pygame.Rect(0, 0, p_rect.width, p_rect.height),
                    width=2,
                    border_radius=CONTROL_CORNER_RADIUS + 2,
                )
                surface.blit(pulse_surf, p_rect.topleft)

    @staticmethod
    def _draw_button_content(
        surface: pygame.Surface,
        rect: pygame.Rect,
        *,
        label: str,
        key_label: str,
        text_color: tuple[int, int, int],
        key_bg: tuple[int, int, int],
        key_fg: tuple[int, int, int],
    ) -> None:
        """Draws centered label + inverted keycap inside a selector action button."""
        font_btn = load_font("ui_bold", 14)
        font_key = load_font("mono_bold", 10)
        lbl_surf = font_btn.render(label, True, text_color)
        key_w = max(20, font_key.size(key_label)[0] + 10)
        gap = 10
        total_w = lbl_surf.get_width() + gap + key_w
        start_x = rect.centerx - total_w // 2

        surface.blit(lbl_surf, lbl_surf.get_rect(midleft=(start_x, rect.centery)))
        draw_keycap(
            surface,
            (start_x + lbl_surf.get_width() + gap, rect.centery - 9),
            key_label,
            bg_color=key_bg,
            text_color=key_fg,
            height=18,
            min_width=key_w,
            padding_x=5,
            font_size=10,
        )

    def _render_right_wing(self, surface: pygame.Surface) -> None:
        """Draws the 45-degree striped right wing and selected sector wireframe dossier."""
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

        card_raw_t = sub_progress(self._intro_progress, 0.15, 0.70)
        if card_raw_t <= 0.0:
            return

        card_t = ease_out_cubic(card_raw_t)
        card_slide_x = int(round(lerp(36.0, 0.0, card_t)))
        card = self.dossier_card_rect.move(card_slide_x, 0)
        schem = self.schematic_rect.move(card_slide_x, 0)

        if card_t < 1.0:
            card_surf = pygame.Surface(card.size, pygame.SRCALPHA)
            local_card = pygame.Rect(0, 0, card.width, card.height)
            local_schem = pygame.Rect(
                schem.left - card.left,
                schem.top - card.top,
                schem.width,
                schem.height,
            )
            self._paint_dossier_card(card_surf, local_card, local_schem)
            card_surf.set_alpha(int(round(255 * card_t)))
            surface.blit(card_surf, card.topleft)
        else:
            self._paint_dossier_card(surface, card, schem)

    def _paint_dossier_card(
        self,
        surface: pygame.Surface,
        card: pygame.Rect,
        schem_rect: pygame.Rect,
    ) -> None:
        """Paints the Obsidian Dossier card and telemetry onto surface."""
        pygame.draw.rect(surface, COLOR_SURFACE_INSPECTOR, card, border_radius=CARD_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            card,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )
        draw_crosshairs(surface, card, inset=8, size=6, color=COLOR_GRID_CROSSHAIR)

        opt = self.selected_option
        grid_n = opt.size if opt is not None else 3

        font_eyebrow = load_font("mono_bold", 10)
        header_cy = card.top + 18

        pip_alpha = breathing_alpha(
            self._ambient_clock_s,
            period_s=CLUE_BREATHE_PERIOD_S,
            min_alpha=160,
            max_alpha=255,
        )
        pip_surf = pygame.Surface((4, 4), pygame.SRCALPHA)
        pip_surf.fill((*COLOR_ACCENT_LIME, pip_alpha))
        surface.blit(pip_surf, (card.left + 14, header_cy - 2))

        surface.blit(
            font_eyebrow.render("SECTOR // TELEMETRY", True, COLOR_TEXT_SECONDARY),
            (card.left + 24, header_cy - 6),
        )
        tag_surf = font_eyebrow.render(f"{grid_n}x{grid_n}", True, COLOR_TEXT_MUTED)
        surface.blit(tag_surf, tag_surf.get_rect(midright=(card.right - 14, header_cy)))

        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (card.left + 14, card.top + 36),
            (card.right - 14, card.top + 36),
            width=1,
        )

        # Public NxN geometric wireframe preview (strictly zero hidden state)
        self._render_grid_wireframe(surface, grid_n, box=schem_rect)

        div_y = schem_rect.bottom + 18
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (card.left + 14, div_y),
            (card.right - 14, div_y),
            width=1,
        )

        total = len(self._options)
        sector_val = f"{self._selected_index + 1:02d} / {total:02d}" if total > 0 else "00 / 00"
        size_val = f"{grid_n}x{grid_n} GRID"
        entities_val = f"{grid_n * grid_n:02d} CELLS"
        is_active = opt is not None and opt.puzzle_id == self._active_puzzle_id
        status_val = "ACTIVE" if is_active else "READY"

        rows = (
            ("SECTOR", sector_val),
            ("BOARD SIZE", size_val),
            ("ENTITIES", entities_val),
            ("STATUS", status_val),
        )
        font_lbl = load_font("mono_bold", 10)
        font_val = load_font("mono_bold", 10)
        row_x = card.left + 14
        row_w = card.width - 28
        left_w = int(row_w * 0.60)
        right_w = row_w - left_w
        row_h = 24
        row_gap = 6
        row_y = div_y + 14

        # Telemetry flash sheen on sector switch
        if self._telemetry_flash_progress < 1.0:
            flash_t = 1.0 - ease_out_cubic(self._telemetry_flash_progress)
            chip_bg = lerp_color(COLOR_VALUE_CHIP_BG, (235, 240, 250), flash_t)
            row_border = lerp_color(COLOR_SURFACE_BORDER, COLOR_ACCENT_CYAN, flash_t * 0.75)
        else:
            chip_bg = COLOR_VALUE_CHIP_BG
            row_border = COLOR_SURFACE_BORDER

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
                chip_bg,
                right_rect,
                border_top_right_radius=CONTROL_CORNER_RADIUS,
                border_bottom_right_radius=CONTROL_CORNER_RADIUS,
            )
            pygame.draw.rect(
                surface,
                row_border,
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

        font_foot = load_font("mono", 9)
        foot_surf = font_foot.render(
            "BOUNDARY-4 ISOLATED // ZERO HIDDEN LEAKS",
            True,
            COLOR_TEXT_MUTED,
        )
        surface.blit(foot_surf, foot_surf.get_rect(midbottom=(card.centerx, card.bottom - 12)))

    def _render_grid_wireframe(
        self,
        surface: pygame.Surface,
        n: int,
        *,
        box: pygame.Rect,
    ) -> None:
        """Draws a neutral NxN wireframe grid illustrating the selected puzzle dimensions."""
        pygame.draw.rect(surface, COLOR_BG, box, border_radius=CARD_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            box,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )

        grid_n = max(2, min(6, int(n)))
        axis_pad = 22
        gap = 5 if grid_n <= 4 else 4
        inner_x = box.left + axis_pad
        inner_y = box.top + axis_pad
        inner_w = box.width - axis_pad - 10
        inner_h = box.height - axis_pad - 10
        cell_w = (inner_w - gap * (grid_n - 1)) // grid_n
        cell_h = (inner_h - gap * (grid_n - 1)) // grid_n

        font_axis = load_font("mono_bold", 10)
        font_tag = load_font("mono", 9 if grid_n <= 4 else 8)

        for c in range(grid_n):
            cx = inner_x + c * (cell_w + gap) + cell_w // 2
            col_lbl = chr(ord("A") + c)
            col_surf = font_axis.render(col_lbl, True, COLOR_TEXT_MUTED)
            surface.blit(col_surf, col_surf.get_rect(center=(cx, box.top + 11)))

        for r in range(grid_n):
            cy = inner_y + r * (cell_h + gap) + cell_h // 2
            row_surf = font_axis.render(str(r + 1), True, COLOR_TEXT_MUTED)
            surface.blit(row_surf, row_surf.get_rect(center=(box.left + 11, cy)))

        for r in range(grid_n):
            for c in range(grid_n):
                cx = inner_x + c * (cell_w + gap)
                cy = inner_y + r * (cell_h + gap)
                cell_rect = pygame.Rect(cx, cy, cell_w, cell_h)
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
                    size=8 if grid_n <= 4 else 6,
                    color=COLOR_GRID_CROSSHAIR,
                )
                coord = f"{chr(ord('A') + c)}{r + 1}"
                tag_surf = font_tag.render(coord, True, COLOR_TEXT_MUTED)
                surface.blit(tag_surf, (cell_rect.left + 4, cell_rect.top + 3))

        # Optical Cyan scanline sweep on sector switch
        if self._schematic_scan_progress < 1.0:
            scan_t = ease_out_cubic(self._schematic_scan_progress)
            scan_y = int(round(lerp(float(inner_y), float(inner_y + inner_h), scan_t)))
            pygame.draw.line(
                surface,
                COLOR_ACCENT_CYAN,
                (inner_x, scan_y),
                (inner_x + inner_w, scan_y),
                width=2,
            )
            wash_h = max(1, min(inner_h, scan_y - inner_y))
            wash_alpha = int(round((1.0 - scan_t) * 45))
            if wash_alpha > 0:
                wash_surf = pygame.Surface((inner_w, wash_h), pygame.SRCALPHA)
                wash_surf.fill((*COLOR_ACCENT_CYAN, wash_alpha))
                surface.blit(wash_surf, (inner_x, inner_y))
        else:
            # Ambient calm radar ping
            radar_phase = (self._ambient_clock_s % _RADAR_CYCLE_S) / _RADAR_CYCLE_S
            if radar_phase < 0.35:
                r_t = ease_out_cubic(radar_phase / 0.35)
                r_y = int(round(lerp(float(inner_y), float(inner_y + inner_h), r_t)))
                r_alpha = int(round((1.0 - r_t * 0.4) * 60))
                if r_alpha > 0:
                    r_surf = pygame.Surface((inner_w, 1), pygame.SRCALPHA)
                    r_surf.fill((*COLOR_ACCENT_CYAN, r_alpha))
                    surface.blit(r_surf, (inner_x, r_y))

    def _render_bottom_bar(self, surface: pygame.Surface) -> None:
        """Draws the 32px bottom utility bar matching the rest of the application."""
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
            ("ARROWS", "Browse"),
            ("Enter", "Deploy"),
            ("LMB", "Select"),
            ("Esc", "Back"),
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

        pip_alpha = breathing_alpha(
            self._ambient_clock_s,
            period_s=CLUE_BREATHE_PERIOD_S,
            min_alpha=160,
            max_alpha=255,
        )
        pip_rect = pygame.Rect(tag_rect.left - 10, cy - 2, 4, 4)
        pip_surf = pygame.Surface((4, 4), pygame.SRCALPHA)
        pip_surf.fill((*COLOR_ACCENT_CYAN, pip_alpha))
        surface.blit(pip_surf, pip_rect)
