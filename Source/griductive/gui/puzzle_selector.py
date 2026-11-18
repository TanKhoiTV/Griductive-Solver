"""Full-viewport Graphic Realism Puzzle Selector screen (DESIGN.md §5.6, §6).

Shown after pressing ``START`` on the Main Menu. Displays all puzzle archives discovered
from ``Source/griductive/core/puzzles/`` with:
- Tactile selectable puzzle rows with size badges, active markers, and ``120 ms`` 4-corner
  bracket reticle lock-on snap.
- Right-wing diagonal matte stripes + floating Obsidian Dossier previewing the chosen
  puzzle's public grid dimensions (``N x N`` wireframe — strict Boundary 4, zero leaks).
- Hero Acid Lime ``DEPLOY [Enter]`` and secondary Charcoal ``BACK [Esc]`` action controls.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

from collections.abc import Sequence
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


class PuzzleSelectorMenu:
    """Full-viewport tactical puzzle archive browser shown between Main Menu and gameplay."""

    def __init__(
        self,
        viewport: pygame.Rect,
        options: Sequence[PuzzleOption] = (),
        active_puzzle_id: str | None = None,
    ) -> None:
        self.viewport = viewport.copy()
        self._options: tuple[PuzzleOption, ...] = tuple(options)
        self._active_puzzle_id: str | None = active_puzzle_id
        self._selected_index: int = 0
        self._scroll_offset: int = 0

        self._intro_progress: float = 0.0
        self._hover_progress: dict[str, float] = {"deploy": 0.0, "back": 0.0}
        self._hover_driven: bool = False
        self._loader_clock_s: float = 0.0
        self._loader_phase: int = 0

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
        """Normalized entry animation progress ``0.0 -> 1.0`` (180 ms)."""
        return self._intro_progress

    def is_reticle_snapping(self) -> bool:
        """Returns True while the 120 ms selection reticle is snapping to a new row."""
        return self._reticle_progress < 1.0

    def hover_progress(self, key: str) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'deploy'`` or ``'back'``."""
        return self._hover_progress.get(key, 0.0)

    def current_stripe_offset(self) -> int:
        """Returns diagonal stripe intro slide offset ``16px -> 0px``."""
        return int(round(lerp(16.0, 0.0, ease_out_expo(self._intro_progress))))

    def get_reticle_state(self) -> tuple[pygame.Rect | None, int, float]:
        """Returns ``(current_rect, padding_px, progress)`` for the row selection reticle."""
        target = self._selected_row_rect()
        if target is None:
            return None, _RETICLE_END_PADDING, 1.0
        if self._reticle_from_rect is None or self._reticle_to_rect is None:
            return target.copy(), _RETICLE_END_PADDING, 1.0

        eased = ease_out_expo(self._reticle_progress)
        rect = lerp_rect(self._reticle_from_rect, self._reticle_to_rect, eased)
        pad = int(round(lerp(float(_RETICLE_START_PADDING), float(_RETICLE_END_PADDING), eased)))
        return rect, pad, self._reticle_progress

    def reset(self, active_puzzle_id: str | None = None) -> None:
        """Resets intro animation and highlights ``active_puzzle_id`` (if provided)."""
        if active_puzzle_id is not None:
            self._active_puzzle_id = active_puzzle_id
            for idx, opt in enumerate(self._options):
                if opt.puzzle_id == active_puzzle_id:
                    self._selected_index = idx
                    break
        self._clamp_scroll()
        self._recalculate_layout()
        self._intro_progress = 0.0
        self._hover_progress = {"deploy": 0.0, "back": 0.0}
        self._hover_driven = False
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
                self._intro_progress + (elapsed / MODAL_WIPE_DURATION_S),
            )

        if self._reticle_progress < 1.0:
            self._reticle_progress = min(
                1.0,
                self._reticle_progress + (elapsed / RETICLE_SNAP_DURATION_S),
            )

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

    def finish_animations(self) -> None:
        """Immediately completes all active selector animations."""
        self._intro_progress = 1.0
        self._sync_reticle_immediate()
        self._hover_progress = {"deploy": 0.0, "back": 0.0}
        self._hover_driven = False

    def handle_click(self, pos: tuple[int, int]) -> SelectorAction | None:
        """Processes left-mouse clicks on puzzle rows, DEPLOY, and BACK."""
        for visible_idx, rect in enumerate(self.row_rects):
            if rect.collidepoint(pos):
                actual_idx = self._scroll_offset + visible_idx
                if actual_idx < len(self._options):
                    if actual_idx == self._selected_index:
                        return "deploy"
                    self.select_index(actual_idx)
                    return "select_option"

        if self.btn_deploy_rect.collidepoint(pos):
            return "deploy" if self._options else None
        if self.btn_back_rect.collidepoint(pos):
            return "back"
        return None

    def handle_key(self, key: int) -> SelectorAction | None:
        """Processes keyboard navigation (↑/↓, W/S, Enter/Space, Esc)."""
        if key == pygame.K_ESCAPE:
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
            return "deploy" if self._options else None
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
        pygame.draw.rect(surface, COLOR_ACCENT_CYAN, pygame.Rect(bar.left + 28, cy - 3, 6, 6))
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

        slide_x = int(round(lerp(-10.0, 0.0, ease_out_expo(self._intro_progress))))
        x = stage.left + 64 + slide_x
        top = stage.top

        font_eyebrow = load_font("mono_bold", 11)
        font_headline = load_font("display", 34)
        font_sub = load_font("serif", 18)

        surface.blit(
            font_eyebrow.render("SYSTEM // SECTOR ARCHIVE", True, COLOR_ACCENT_CYAN),
            (x, top + 34),
        )
        surface.blit(
            font_headline.render("SELECT PUZZLE", True, COLOR_TEXT_PRIMARY),
            (x, top + 54),
        )
        surface.blit(
            font_sub.render("Choose a deduction sector to deploy.", True, COLOR_TEXT_SECONDARY),
            (x, top + 98),
        )

        # Structural 1px hairline below header
        div_y = top + 132
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (stage.left + 64, div_y),
            (stage.right - 64, div_y),
            width=1,
        )
        pygame.draw.line(
            surface,
            COLOR_ACCENT_CYAN,
            (stage.left + 64, div_y),
            (stage.left + 106, div_y),
            width=2,
        )

        if not self._options:
            font_empty = load_font("mono", 12)
            empty_surf = font_empty.render(
                "NO PUZZLE ARCHIVES FOUND IN PUZZLES DIRECTORY.",
                True,
                COLOR_TEXT_MUTED,
            )
            surface.blit(empty_surf, (stage.left + 64, top + 180))
        else:
            self._render_puzzle_rows(surface, mouse_pos=mouse_pos)

        # Action buttons: DEPLOY [Enter] & BACK [Esc]
        self._render_action_buttons(surface, mouse_pos=mouse_pos)

    def _render_puzzle_rows(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws visible selectable puzzle archive cards and the animated selection reticle."""
        font_idx = load_font("mono_bold", 11)
        font_size = load_font("mono_bold", 11)
        font_title = load_font("ui_bold", 15)
        font_sub = load_font("mono", 10)

        for visible_idx, row_rect in enumerate(self.row_rects):
            actual_idx = self._scroll_offset + visible_idx
            if actual_idx >= len(self._options):
                break
            opt = self._options[actual_idx]
            is_selected = actual_idx == self._selected_index
            is_hovered = row_rect.collidepoint(mouse_pos)
            is_active = self._active_puzzle_id == opt.puzzle_id

            if is_selected:
                bg = COLOR_SURFACE_ELEVATED
                border = COLOR_ACCENT_LIME
                rail = COLOR_ACCENT_LIME
            elif is_hovered:
                bg = COLOR_BTN_CONTROL_HOVER
                border = COLOR_BORDER_STRONG
                rail = COLOR_BORDER_STRONG
            else:
                bg = COLOR_SURFACE_INSPECTOR
                border = COLOR_SURFACE_BORDER
                rail = COLOR_SURFACE_BORDER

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
            surface.blit(idx_surf, idx_surf.get_rect(center=(row_rect.left + 26, row_rect.centery)))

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

            # Right status tag
            status_text = "ACTIVE" if is_active else ("SELECTED" if is_selected else "READY")
            status_color = (
                COLOR_ACCENT_LIME
                if is_active
                else (COLOR_ACCENT_CYAN if is_selected else COLOR_TEXT_MUTED)
            )
            st_surf = font_idx.render(status_text, True, status_color)
            st_rect = st_surf.get_rect(midright=(row_rect.right - 16, row_rect.centery))
            surface.blit(st_surf, st_rect)

        # Scroll hint when archive exceeds visible window
        if len(self._options) > _MAX_VISIBLE_ROWS:
            font_hint = load_font("mono", 10)
            showing = (
                f"SHOWING {self._scroll_offset + 1}-"
                f"{min(len(self._options), self._scroll_offset + _MAX_VISIBLE_ROWS)}"
                f" OF {len(self._options)}"
            )
            surface.blit(
                font_hint.render(showing, True, COLOR_TEXT_MUTED),
                (self.row_rects[0].left, self.row_rects[-1].bottom + 8),
            )

        # Animated 4-corner stark white bracket reticle around selected row
        reticle_rect, reticle_pad, _ = self.get_reticle_state()
        if reticle_rect is not None:
            draw_reticle(surface, reticle_rect, arm=9, thickness=2, padding=reticle_pad)

    def _render_action_buttons(
        self,
        surface: pygame.Surface,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws hero Acid Lime DEPLOY button and secondary Charcoal BACK button."""

        def _hover_t(key: str, rect: pygame.Rect) -> float:
            if self._hover_driven:
                return ease_out_cubic(self._hover_progress[key])
            return 1.0 if rect.collidepoint(mouse_pos) else 0.0

        # DEPLOY [Enter] (Hero Acid Lime CTA)
        d_t = _hover_t("deploy", self.btn_deploy_rect)
        d_bg = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, d_t)
        pygame.draw.rect(surface, d_bg, self.btn_deploy_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            d_bg,
            self.btn_deploy_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        self._draw_button_content(
            surface,
            self.btn_deploy_rect,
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

        pygame.draw.rect(surface, b_bg, self.btn_back_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            b_border,
            self.btn_back_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )
        self._draw_button_content(
            surface,
            self.btn_back_rect,
            label="BACK",
            key_label="Esc",
            text_color=COLOR_TEXT_PRIMARY,
            key_bg=b_key_bg,
            key_fg=b_key_fg,
        )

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

        card = self.dossier_card_rect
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
        pygame.draw.rect(
            surface,
            COLOR_ACCENT_LIME,
            pygame.Rect(card.left + 14, header_cy - 2, 4, 4),
        )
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
        self._render_grid_wireframe(surface, grid_n)

        div_y = self.schematic_rect.bottom + 18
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

        font_foot = load_font("mono", 9)
        foot_surf = font_foot.render(
            "BOUNDARY-4 ISOLATED // ZERO HIDDEN LEAKS",
            True,
            COLOR_TEXT_MUTED,
        )
        surface.blit(foot_surf, foot_surf.get_rect(midbottom=(card.centerx, card.bottom - 12)))

    def _render_grid_wireframe(self, surface: pygame.Surface, n: int) -> None:
        """Draws a neutral NxN wireframe grid illustrating the selected puzzle dimensions."""
        box = self.schematic_rect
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

        pip_rect = pygame.Rect(tag_rect.left - 10, cy - 2, 4, 4)
        pygame.draw.rect(surface, COLOR_ACCENT_CYAN, pip_rect)
