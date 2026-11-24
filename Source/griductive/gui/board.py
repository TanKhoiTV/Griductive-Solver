"""Tactical board and character card renderer for Griductive GUI (§4.1, DESIGN.md §5.2, B4).

Renders the N x N puzzle grid, tracked monospace coordinate axes, Graphic Realism
face-down/face-up character cards, Electric Cyan clue-region highlights, Acid Lime
forced-hint markers, and the 4-corner stark white selection reticle strictly from
PublicState — with zero access to hidden state or solver logic.
"""

from __future__ import annotations

import pygame

from griductive.core.contracts import Cell, Clue, PublicState, Status, Verdict
from griductive.gui.avatar import AvatarRenderer, draw_avatar
from griductive.gui.clue_view import format_clue_text, wrap_clue_lines
from griductive.gui.fx import (
    BOARD_INTRO_DURATION_S,
    CLUE_BREATHE_PERIOD_S,
    CLUE_SCAN_DURATION_S,
    FLIP_DURATION_S,
    PROOF_PULSE_DURATION_S,
    REFUSAL_CARD_FLASH_DURATION_S,
    REFUSAL_NOT_PROVABLE_DURATION_S,
    RETICLE_SNAP_DURATION_S,
    amber_pulse_alpha,
    breathing_alpha,
    card_cascade_window,
    ease_out_cubic,
    ease_out_expo,
    flip_scale,
    is_flip_flash_frame,
    lerp,
    lerp_color,
    lerp_rect,
    sub_progress,
)
from griductive.gui.primitives import draw_crosshair, draw_reticle
from griductive.gui.theme import (
    CARD_CORNER_RADIUS,
    CARD_PADDING,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_CARD_BACK,
    COLOR_CARD_BACK_ACCENT,
    COLOR_CARD_BG,
    COLOR_HIGHLIGHT_BORDER,
    COLOR_HIGHLIGHT_FILL,
    COLOR_HINT_BORDER,
    COLOR_INK_DARK,
    COLOR_REFUSAL_CONTRADICTED,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_RETICLE,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_INNOCENT,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FPS,
    GRID_HEADER_SIZE,
    GRID_LEFT_MARGIN,
    GRID_TOP_MARGIN,
    ColorRGB,
    load_font,
)

# 60%-intensity semantic outer borders for face-up revealed cards (DESIGN.md §5.2)
_COLOR_BORDER_INNOCENT: ColorRGB = (0, 145, 76)
_COLOR_BORDER_CRIMINAL: ColorRGB = (160, 30, 44)
_COLOR_HINT_WASH = (200, 255, 0, 22)
_COLOR_WHITE: ColorRGB = (255, 255, 255)


def _split_cell_coord(cell: Cell | None) -> tuple[str | None, str | None]:
    """Splits a cell coordinate like ``'B2'`` into ``('B', '2')``."""
    if not cell or len(cell) < 2:
        return None, None
    return cell[0].upper(), cell[1:]


def _truncate_text(text: str, font: pygame.font.Font, max_width: int) -> str:
    """Truncates a single line with an ellipsis so it never overflows ``max_width``."""
    if max_width <= 8 or font.size(text)[0] <= max_width:
        return text
    ellipsis = "..."
    trimmed = text
    while trimmed and font.size(f"{trimmed}{ellipsis}")[0] > max_width:
        trimmed = trimmed[:-1]
    return f"{trimmed}{ellipsis}" if trimmed else ellipsis


def _draw_status_glyph(
    surface: pygame.Surface,
    kind: str,
    center: tuple[int, int],
    color: ColorRGB,
    size: int = 8,
) -> None:
    """Draws a crisp procedural checkmark (innocent) or X cross (criminal) glyph."""
    cx, cy = int(center[0]), int(center[1])
    r = max(3, size // 2)
    if kind == "innocent":
        pts = (
            (cx - r, cy),
            (cx - r // 3, cy + r - 1),
            (cx + r, cy - r + 1),
        )
        pygame.draw.lines(surface, color, False, pts, width=2)
    else:
        pygame.draw.line(surface, color, (cx - r + 1, cy - r + 1), (cx + r - 1, cy + r - 1), 2)
        pygame.draw.line(surface, color, (cx + r - 1, cy - r + 1), (cx - r + 1, cy + r - 1), 2)


class BoardRenderer:
    """Renders the game board from PublicState using Pygame surfaces."""

    def __init__(
        self,
        rect: pygame.Rect | None = None,
        *,
        avatar_renderer: AvatarRenderer | None = None,
        avatar_seed: int | str | None = None,
    ) -> None:
        """Initialises board layout bounds.

        Args:
            rect: Bounding rectangle on the screen allocated for the grid board.
            avatar_renderer: Optional custom ``AvatarRenderer`` for procedural character icons.
            avatar_seed: Optional deterministic seed forwarded to procedural avatar generation.
        """
        self.bounds = rect or pygame.Rect(
            GRID_LEFT_MARGIN,
            GRID_TOP_MARGIN,
            720,
            600,
        )
        self._avatar_renderer = avatar_renderer
        self.avatar_seed = avatar_seed
        self._cell_rects: dict[Cell, pygame.Rect] = {}

        # Mechanical-optical animation states (DESIGN.md §6)
        self._flip_animations: dict[Cell, float] = {}
        self._proof_pulses: dict[Cell, float] = {}
        self._cell_refusals: dict[Cell, tuple[Verdict, float]] = {}

        # Reticle lock-on snap state (120 ms ease_out_expo + +6px -> +2px contraction)
        self._reticle_cell: Cell | None = None
        self._reticle_from_rect: pygame.Rect | None = None
        self._reticle_to_rect: pygame.Rect | None = None
        self._reticle_progress: float = 1.0

        # Clue region scan-in (160 ms) + breathing loop (1.8 s)
        self._active_highlight_key: frozenset[Cell] = frozenset()
        self._clue_scan_progress: float = 1.0
        self._clue_breathe_elapsed: float = 0.0

        # Board entrance cascade animation (450 ms diagonal wave + scanline sweep)
        self._intro_progress: float = 1.0

    def calculate_layout(self, n: int) -> None:
        """Calculates grid cell rectangles for an n x n board."""
        self._cell_rects.clear()

        avail_w = self.bounds.width - GRID_HEADER_SIZE - (n * CARD_PADDING)
        avail_h = self.bounds.height - GRID_HEADER_SIZE - (n * CARD_PADDING)
        card_w = max(40, avail_w // n)
        card_h = max(40, avail_h // n)

        for row in range(1, n + 1):
            for col in range(n):
                cell_id: Cell = f"{chr(ord('A') + col)}{row}"
                x = (
                    self.bounds.x
                    + GRID_HEADER_SIZE
                    + col * (card_w + CARD_PADDING)
                    + CARD_PADDING // 2
                )
                y = (
                    self.bounds.y
                    + GRID_HEADER_SIZE
                    + (row - 1) * (card_h + CARD_PADDING)
                    + CARD_PADDING // 2
                )
                self._cell_rects[cell_id] = pygame.Rect(x, y, card_w, card_h)

    def cell_at(self, pos: tuple[int, int]) -> Cell | None:
        """Returns the cell id corresponding to screen coordinate pos, if any."""
        for cell_id, rect in self._cell_rects.items():
            if rect.collidepoint(pos):
                return cell_id
        return None

    def get_cell_rect(self, cell: Cell) -> pygame.Rect | None:
        """Returns the screen bounding rectangle for a given cell id."""
        return self._cell_rects.get(cell)

    def trigger_card_flip(self, cell: Cell) -> None:
        """Initiates a 260 ms card flip and synchronized 200 ms Signal Mint proof pulse."""
        self._flip_animations[cell] = 0.0
        self._proof_pulses[cell] = 0.0

    def trigger_proof_pulse(self, cell: Cell) -> None:
        """Initiates an expanding 1px Signal Mint proof ring around ``cell`` (200 ms)."""
        self._proof_pulses[cell] = 0.0

    def trigger_cell_refusal(self, cell: Cell, verdict: Verdict) -> None:
        """Initiates refusal border feedback on ``cell`` (amber pulse or crimson flash)."""
        if verdict in ("NOT_PROVABLE", "CONTRADICTED"):
            self._cell_refusals[cell] = (verdict, 0.0)

    def is_card_flipping(self, cell: Cell) -> bool:
        """Returns True if the card at cell is currently animating its flip."""
        return cell in self._flip_animations

    def is_proof_pulsing(self, cell: Cell) -> bool:
        """Returns True if the expanding Signal Mint proof pulse is active for ``cell``."""
        return cell in self._proof_pulses

    def is_cell_refusal_animating(self, cell: Cell) -> bool:
        """Returns True if a refusal border flash/pulse is active for ``cell``."""
        return cell in self._cell_refusals

    def is_reticle_snapping(self) -> bool:
        """Returns True while the 4-corner reticle is interpolating between cells."""
        return (
            self._reticle_from_rect is not None
            and self._reticle_to_rect is not None
            and self._reticle_progress < 1.0
        )

    def get_reticle_state(self) -> tuple[pygame.Rect | None, int, float]:
        """Returns ``(current_rect, padding_px, progress)`` for the active selection reticle."""
        if self._reticle_to_rect is None:
            return None, 2, 1.0
        src = self._reticle_from_rect or self._reticle_to_rect
        eased = ease_out_expo(self._reticle_progress)
        rect = lerp_rect(src, self._reticle_to_rect, eased)
        padding = int(round(lerp(6.0, 2.0, eased)))
        return rect, padding, self._reticle_progress

    @property
    def clue_scan_progress(self) -> float:
        """Normalized progress (``0.0 -> 1.0``) of the active clue-region scanline sweep."""
        return self._clue_scan_progress

    def is_clue_scanning(self) -> bool:
        """Returns True while the 160 ms cyan scanline entry sweep is in progress."""
        return bool(self._active_highlight_key) and self._clue_scan_progress < 1.0

    def clue_border_alpha(self) -> int:
        """Returns the current Electric Cyan border alpha (185..255 breathing in idle)."""
        if not self._active_highlight_key:
            return 255
        if self._clue_scan_progress < 1.0:
            return int(round(255 * ease_out_cubic(self._clue_scan_progress)))
        return breathing_alpha(self._clue_breathe_elapsed, period_s=CLUE_BREATHE_PERIOD_S)

    @property
    def intro_progress(self) -> float:
        """Normalized entrance cascade progress ``0.0 -> 1.0`` (450 ms)."""
        return self._intro_progress

    def is_intro_animating(self) -> bool:
        """Returns True if the board entrance wave cascade is actively playing."""
        return self._intro_progress < 1.0

    def trigger_intro_cascade(self) -> None:
        """Initiates the 450 ms diagonal wave entrance cascade for the puzzle board."""
        self._intro_progress = 0.0

    def finish_animations(self) -> None:
        """Immediately completes all active board animations deterministically."""
        self._flip_animations.clear()
        self._proof_pulses.clear()
        self._cell_refusals.clear()
        self._reticle_progress = 1.0
        if self._reticle_to_rect is not None:
            self._reticle_from_rect = self._reticle_to_rect.copy()
        self._clue_scan_progress = 1.0
        self._clue_breathe_elapsed = 0.0
        self._intro_progress = 1.0

    def update_animations(
        self,
        step: float | None = None,
        dt: float | None = None,
    ) -> None:
        """Deterministically advances all active board animations.

        Args:
            step: Optional normalized card-flip progress increment (backward-compatible API).
            dt: Optional elapsed time in seconds (defaults to ``1.0 / FPS`` at 60 FPS).
        """
        if dt is not None:
            elapsed_dt = max(0.0, float(dt))
            flip_step = elapsed_dt / FLIP_DURATION_S
        elif step is not None:
            flip_step = max(0.0, float(step))
            elapsed_dt = flip_step * FLIP_DURATION_S
        else:
            elapsed_dt = 1.0 / FPS
            flip_step = elapsed_dt / FLIP_DURATION_S

        # 0. Board entrance cascade progress (450 ms)
        if self._intro_progress < 1.0:
            self._intro_progress = min(
                1.0,
                self._intro_progress + elapsed_dt / BOARD_INTRO_DURATION_S,
            )

        # 1. Card flip progress (260 ms)
        completed_flips: list[Cell] = []
        for cell, progress in self._flip_animations.items():
            new_prog = progress + flip_step
            if new_prog >= 1.0:
                completed_flips.append(cell)
            else:
                self._flip_animations[cell] = new_prog
        for cell in completed_flips:
            del self._flip_animations[cell]

        # 2. Signal Mint proof pulse (200 ms)
        if self._proof_pulses:
            pulse_step = elapsed_dt / PROOF_PULSE_DURATION_S
            completed_pulses: list[Cell] = []
            for cell, progress in self._proof_pulses.items():
                new_prog = progress + pulse_step
                if new_prog >= 1.0:
                    completed_pulses.append(cell)
                else:
                    self._proof_pulses[cell] = new_prog
            for cell in completed_pulses:
                del self._proof_pulses[cell]

        # 3. Reticle lock-on snap (120 ms)
        if self._reticle_progress < 1.0:
            self._reticle_progress = min(
                1.0,
                self._reticle_progress + elapsed_dt / RETICLE_SNAP_DURATION_S,
            )
            if self._reticle_progress >= 1.0 and self._reticle_to_rect is not None:
                self._reticle_from_rect = self._reticle_to_rect.copy()

        # 4. Clue region scan-in (160 ms) + 1.8 s idle breathing loop
        if self._active_highlight_key:
            if self._clue_scan_progress < 1.0:
                self._clue_scan_progress = min(
                    1.0,
                    self._clue_scan_progress + elapsed_dt / CLUE_SCAN_DURATION_S,
                )
            else:
                self._clue_breathe_elapsed = (
                    self._clue_breathe_elapsed + elapsed_dt
                ) % CLUE_BREATHE_PERIOD_S

        # 5. Cell refusal border flash/pulse (220 ms amber / 140 ms crimson)
        if self._cell_refusals:
            completed_refusals: list[Cell] = []
            for cell, (verdict, progress) in self._cell_refusals.items():
                dur = (
                    REFUSAL_NOT_PROVABLE_DURATION_S
                    if verdict == "NOT_PROVABLE"
                    else REFUSAL_CARD_FLASH_DURATION_S
                )
                new_prog = progress + (elapsed_dt / dur)
                if new_prog >= 1.0:
                    completed_refusals.append(cell)
                else:
                    self._cell_refusals[cell] = (verdict, new_prog)
            for cell in completed_refusals:
                del self._cell_refusals[cell]

    @staticmethod
    def is_cell_revealed(cell: Cell, state: PublicState) -> bool:
        """Returns True if the card at cell is face-up (revealed) in PublicState."""
        return any(rc.cell == cell for rc in state.revealed)

    @staticmethod
    def get_revealed_clue(cell: Cell, state: PublicState) -> Clue | None:
        """Returns the revealed Clue for cell from PublicState, or None if face-down."""
        for rc in state.revealed:
            if rc.cell == cell:
                return rc.clue
        return None

    def render(
        self,
        surface: pygame.Surface,
        state: PublicState,
        highlight_cells: set[Cell] | None = None,
        selected_cell: Cell | None = None,
        hint_cell: Cell | None = None,
        clue_source_cell: Cell | None = None,
        advance_animations: bool = True,
        dt: float | None = None,
    ) -> None:
        """Renders the full puzzle board from PublicState alone.

        Args:
            surface: Target Pygame drawing surface.
            state: Current PublicState.
            highlight_cells: Optional set of cell ids to highlight (from ``Clue.region_cells``).
            selected_cell: Optional cell id currently focused/selected.
            hint_cell: Optional forced cell id highlighted by the Hint control.
            clue_source_cell: Optional revealed cell id whose clue region is actively highlighted.
            advance_animations: Whether to advance deterministic animation ticks at end of render.
            dt: Optional elapsed frame time in seconds when ``advance_animations`` is True.
        """
        n = state.n
        self.calculate_layout(n)

        highlight_cells = highlight_cells or set()
        proved_dict: dict[Cell, Status] = dict(state.proved)
        revealed_dict: dict[Cell, Clue] = {rc.cell: rc.clue for rc in state.revealed}
        info_dict = {c.id: c for c in state.cells}

        # Determine active clue source (explicit or inferred when selected cell is revealed)
        active_clue_source = clue_source_cell
        if active_clue_source is None and selected_cell in revealed_dict:
            active_clue_source = selected_cell

        # Show cyan clue-region overlay for referenced region cells (not plain unsolved selection)
        plain_unsolved_selection = (
            active_clue_source is None
            and hint_cell is None
            and selected_cell is not None
            and highlight_cells == {selected_cell}
        )

        # Sync clue-region scan-in & breathing loop state
        active_region_cells = (
            frozenset(
                c
                for c in highlight_cells
                if c in self._cell_rects and c != hint_cell and not plain_unsolved_selection
            )
            if highlight_cells
            else frozenset()
        )
        if active_region_cells != self._active_highlight_key:
            self._active_highlight_key = active_region_cells
            self._clue_scan_progress = 0.0 if active_region_cells else 1.0
            self._clue_breathe_elapsed = 0.0

        # Sync reticle lock-on snap state (first selection locks immediately; cell changes snap)
        self._sync_reticle_target(selected_cell)

        # 1. Draw tracked monospace coordinate axes with active column/row highlight
        hdr_alpha = (
            255
            if self._intro_progress >= 1.0
            else int(
                round(
                    lerp(0.0, 255.0, ease_out_cubic(sub_progress(self._intro_progress, 0.04, 0.45)))
                )
            )
        )
        self._render_headers(surface, n, selected_cell=selected_cell, alpha=hdr_alpha)

        # 2. Draw N x N character cards
        for cell_id, rect in self._cell_rects.items():
            info = info_dict.get(cell_id)
            status = proved_dict.get(cell_id)
            clue = revealed_dict.get(cell_id)
            is_revealed = cell_id in revealed_dict
            is_hinted = cell_id == hint_cell
            is_clue_source = cell_id == active_clue_source and is_revealed
            is_region_highlight = cell_id in active_region_cells

            # Staggered diagonal cascade entrance calculation
            card_alpha = 255
            card_draw_rect = rect
            if self._intro_progress < 1.0:
                col_idx = ord(cell_id[0]) - ord("A")
                row_idx = int(cell_id[1:]) - 1
                c_start, c_end = card_cascade_window(row_idx, col_idx, n)
                raw_t = sub_progress(self._intro_progress, c_start, c_end)
                if raw_t <= 0.0:
                    continue  # Card has not entered the stage yet
                eased_t = ease_out_cubic(raw_t)
                slide_dy = int(round(lerp(-18.0, 0.0, eased_t)))
                card_alpha = int(round(lerp(0.0, 255.0, eased_t)))
                card_draw_rect = rect.move(0, slide_dy)

            if cell_id in self._flip_animations:
                progress = self._flip_animations[cell_id]
                scale = flip_scale(progress)
                showing_revealed = is_revealed if progress >= 0.5 else False
                showing_clue = clue if progress >= 0.5 else None
                showing_status = status if progress >= 0.5 else None

                card_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                local_rect = pygame.Rect(0, 0, rect.width, rect.height)
                self._render_card(
                    card_surf,
                    rect=local_rect,
                    cell_id=cell_id,
                    name=info.name if info else cell_id,
                    profession=info.profession if info else "",
                    status=showing_status,
                    is_revealed=showing_revealed,
                    clue=showing_clue,
                    is_region_highlight=is_region_highlight,
                    is_clue_source=is_clue_source and showing_revealed,
                    is_hinted=is_hinted,
                )
                scaled_w = max(2, int(round(rect.width * scale)))
                scaled_surf = pygame.transform.scale(card_surf, (scaled_w, rect.height))
                dest_rect = scaled_surf.get_rect(center=card_draw_rect.center)
                if card_alpha < 255:
                    scaled_surf.set_alpha(card_alpha)
                surface.blit(scaled_surf, dest_rect)

                # 2-frame vertical 3px stark white / Acid Lime optical flash seam at midpoint 0.5
                if is_flip_flash_frame(progress):
                    self._render_flip_flash_seam(surface, card_draw_rect)
            elif card_alpha < 255:
                card_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                local_rect = pygame.Rect(0, 0, rect.width, rect.height)
                self._render_card(
                    card_surf,
                    rect=local_rect,
                    cell_id=cell_id,
                    name=info.name if info else cell_id,
                    profession=info.profession if info else "",
                    status=status,
                    is_revealed=is_revealed,
                    clue=clue,
                    is_region_highlight=is_region_highlight,
                    is_clue_source=is_clue_source,
                    is_hinted=is_hinted,
                )
                card_surf.set_alpha(card_alpha)
                surface.blit(card_surf, card_draw_rect.topleft)
            else:
                self._render_card(
                    surface,
                    rect=card_draw_rect,
                    cell_id=cell_id,
                    name=info.name if info else cell_id,
                    profession=info.profession if info else "",
                    status=status,
                    is_revealed=is_revealed,
                    clue=clue,
                    is_region_highlight=is_region_highlight,
                    is_clue_source=is_clue_source,
                    is_hinted=is_hinted,
                )

            # Cell-level refusal micro-feedback (amber pulse / crimson flash)
            if cell_id in self._cell_refusals:
                verdict, ref_prog = self._cell_refusals[cell_id]
                self._render_cell_refusal_overlay(surface, card_draw_rect, verdict, ref_prog)

        # 3. Draw expanding 1px Signal Mint proof pulses (0 -> 6px outward) above cards & gutters
        for cell_id, pulse_prog in self._proof_pulses.items():
            cell_rect = self._cell_rects.get(cell_id)
            if cell_rect is not None:
                self._render_proof_pulse(surface, cell_rect, pulse_prog)

        # Optical Electric Cyan scanline sweep during board entrance cascade
        if self._intro_progress < 1.0:
            scan_raw = sub_progress(self._intro_progress, 0.12, 0.82)
            if 0.0 < scan_raw < 1.0:
                scan_t = ease_out_cubic(scan_raw)
                scan_y = int(round(lerp(float(self.bounds.top), float(self.bounds.bottom), scan_t)))
                scan_left = self.bounds.left + GRID_HEADER_SIZE
                scan_right = self.bounds.right
                pygame.draw.line(
                    surface,
                    COLOR_ACCENT_CYAN,
                    (scan_left, scan_y),
                    (scan_right, scan_y),
                    width=1,
                )
                glow_alpha = int(round(lerp(110.0, 0.0, scan_t)))
                if glow_alpha > 0 and scan_y - 2 >= self.bounds.top:
                    glow_w = max(1, scan_right - scan_left)
                    glow_surf = pygame.Surface((glow_w, 2), pygame.SRCALPHA)
                    glow_rgba = (
                        COLOR_ACCENT_CYAN[0],
                        COLOR_ACCENT_CYAN[1],
                        COLOR_ACCENT_CYAN[2],
                        glow_alpha,
                    )
                    glow_surf.fill(glow_rgba)
                    surface.blit(glow_surf, (scan_left, scan_y - 2))

        # 4. Draw stark white 4-corner selection reticle on top of cards & gutters
        reticle_rect, reticle_padding, _ = self.get_reticle_state()
        if reticle_rect is not None:
            draw_reticle_flag = True
            arm = 8 if reticle_rect.width < 150 else 10
            cur_padding = reticle_padding
            if self._intro_progress < 1.0:
                ret_raw = sub_progress(self._intro_progress, 0.50, 0.95)
                if ret_raw <= 0.0:
                    draw_reticle_flag = False
                else:
                    ret_eased = ease_out_expo(ret_raw)
                    cur_padding = int(round(lerp(8.0, float(reticle_padding), ret_eased)))
            if draw_reticle_flag:
                draw_reticle(surface, reticle_rect, arm=arm, thickness=2, padding=cur_padding)

        # 5. Advance deterministic animation ticks
        if advance_animations:
            self.update_animations(dt=dt)

    def _sync_reticle_target(self, selected_cell: Cell | None) -> None:
        """Updates reticle interpolation endpoints when ``selected_cell`` changes."""
        if selected_cell is None or selected_cell not in self._cell_rects:
            self._reticle_cell = None
            self._reticle_from_rect = None
            self._reticle_to_rect = None
            self._reticle_progress = 1.0
            return

        target_rect = self._cell_rects[selected_cell]
        if self._reticle_cell is None or self._reticle_to_rect is None:
            self._reticle_from_rect = target_rect.copy()
            self._reticle_to_rect = target_rect.copy()
            self._reticle_progress = 1.0
        elif selected_cell != self._reticle_cell:
            curr_rect, _, _ = self.get_reticle_state()
            self._reticle_from_rect = (
                curr_rect.copy() if curr_rect is not None else self._reticle_to_rect.copy()
            )
            self._reticle_to_rect = target_rect.copy()
            self._reticle_progress = 0.0
        else:
            self._reticle_to_rect = target_rect.copy()
        self._reticle_cell = selected_cell

    @staticmethod
    def _render_flip_flash_seam(surface: pygame.Surface, rect: pygame.Rect) -> None:
        """Draws the 2-frame vertical 3px Acid Lime / stark white flash seam at flip midpoint."""
        seam_h = rect.height + 4
        seam_top = rect.top - 2
        outer_seam = pygame.Rect(rect.centerx - 1, seam_top, 3, seam_h)
        pygame.draw.rect(surface, COLOR_ACCENT_LIME, outer_seam)
        pygame.draw.line(
            surface,
            COLOR_RETICLE,
            (rect.centerx, seam_top),
            (rect.centerx, seam_top + seam_h - 1),
            width=1,
        )

    @staticmethod
    def _render_proof_pulse(
        surface: pygame.Surface,
        rect: pygame.Rect,
        progress: float,
    ) -> None:
        """Draws an expanding 1px Signal Mint perimeter ring (0 -> 6px, alpha 255 -> 0)."""
        eased = ease_out_cubic(progress)
        expand = int(round(6.0 * eased))
        alpha = max(0, min(255, int(round(255.0 * (1.0 - eased)))))
        if alpha <= 0:
            return

        ring_rect = rect.inflate(expand * 2, expand * 2)
        ring_surf = pygame.Surface((ring_rect.width, ring_rect.height), pygame.SRCALPHA)
        ring_color = (
            COLOR_STATUS_INNOCENT[0],
            COLOR_STATUS_INNOCENT[1],
            COLOR_STATUS_INNOCENT[2],
            alpha,
        )
        pygame.draw.rect(
            ring_surf,
            ring_color,
            ring_surf.get_rect(),
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )
        surface.blit(ring_surf, ring_rect.topleft)

    @staticmethod
    def _render_cell_refusal_overlay(
        surface: pygame.Surface,
        rect: pygame.Rect,
        verdict: Verdict,
        progress: float,
    ) -> None:
        """Draws Hazard Amber border pulse (NOT_PROVABLE) or Signal Crimson flash (CONTRADICTED)."""
        overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        local_rect = overlay.get_rect()
        if verdict == "NOT_PROVABLE":
            alpha = amber_pulse_alpha(progress, min_alpha=140, max_alpha=255)
            border_rgba = (
                COLOR_REFUSAL_NOT_PROVABLE[0],
                COLOR_REFUSAL_NOT_PROVABLE[1],
                COLOR_REFUSAL_NOT_PROVABLE[2],
                alpha,
            )
            pygame.draw.rect(
                overlay,
                border_rgba,
                local_rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
        elif verdict == "CONTRADICTED":
            alpha = max(0, min(255, int(round(255.0 * (1.0 - ease_out_cubic(progress))))))
            if alpha <= 0:
                return
            wash_rgba = (
                COLOR_REFUSAL_CONTRADICTED[0],
                COLOR_REFUSAL_CONTRADICTED[1],
                COLOR_REFUSAL_CONTRADICTED[2],
                max(0, alpha // 6),
            )
            border_rgba = (
                COLOR_REFUSAL_CONTRADICTED[0],
                COLOR_REFUSAL_CONTRADICTED[1],
                COLOR_REFUSAL_CONTRADICTED[2],
                alpha,
            )
            overlay.fill(wash_rgba)
            pygame.draw.rect(
                overlay,
                border_rgba,
                local_rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
        surface.blit(overlay, rect.topleft)

    def _render_headers(
        self,
        surface: pygame.Surface,
        n: int,
        selected_cell: Cell | None = None,
        alpha: int = 255,
    ) -> None:
        """Draws tracked monospace axis headers (A.., 1..) with centered 4px ticks."""
        if alpha <= 0:
            return
        font_axis = load_font("mono_bold", 12)
        active_col, active_row = _split_cell_coord(selected_cell)
        t_alpha = min(1.0, max(0.0, alpha / 255.0))

        # Column letters (A, B, C...)
        for col in range(n):
            col_letter = chr(ord("A") + col)
            cell_rect = self._cell_rects.get(f"{col_letter}1")
            if cell_rect is None:
                continue

            is_active = col_letter == active_col
            target_label = COLOR_TEXT_PRIMARY if is_active else COLOR_TEXT_SECONDARY
            target_tick = COLOR_ACCENT_LIME if is_active else COLOR_SURFACE_BORDER
            label_color = (
                target_label
                if t_alpha >= 1.0
                else lerp_color(COLOR_BG, target_label, t_alpha)
            )
            tick_color = (
                target_tick
                if t_alpha >= 1.0
                else lerp_color(COLOR_BG, target_tick, t_alpha)
            )

            header_rect = pygame.Rect(
                cell_rect.x,
                self.bounds.y,
                cell_rect.width,
                GRID_HEADER_SIZE - 6,
            )
            text_surf = font_axis.render(col_letter, True, label_color)
            surface.blit(text_surf, text_surf.get_rect(center=header_rect.center))

            # Centered 4px vertical axis tick below the label
            tick_x = cell_rect.centerx
            tick_top = header_rect.bottom
            pygame.draw.line(
                surface,
                tick_color,
                (tick_x, tick_top),
                (tick_x, tick_top + 4),
                width=2 if is_active else 1,
            )

        # Row numbers (1, 2, 3...)
        for row in range(1, n + 1):
            row_str = str(row)
            cell_rect = self._cell_rects.get(f"A{row}")
            if cell_rect is None:
                continue

            is_active = row_str == active_row
            target_label = COLOR_TEXT_PRIMARY if is_active else COLOR_TEXT_SECONDARY
            target_tick = COLOR_ACCENT_LIME if is_active else COLOR_SURFACE_BORDER
            label_color = (
                target_label
                if t_alpha >= 1.0
                else lerp_color(COLOR_BG, target_label, t_alpha)
            )
            tick_color = (
                target_tick
                if t_alpha >= 1.0
                else lerp_color(COLOR_BG, target_tick, t_alpha)
            )

            header_rect = pygame.Rect(
                self.bounds.x,
                cell_rect.y,
                GRID_HEADER_SIZE - 6,
                cell_rect.height,
            )
            text_surf = font_axis.render(row_str, True, label_color)
            surface.blit(text_surf, text_surf.get_rect(center=header_rect.center))

            # Centered 4px horizontal axis tick right of the label
            tick_y = cell_rect.centery
            tick_left = header_rect.right
            pygame.draw.line(
                surface,
                tick_color,
                (tick_left, tick_y),
                (tick_left + 4, tick_y),
                width=2 if is_active else 1,
            )

    def _card_typography(self, rect: pygame.Rect) -> dict[str, int]:
        """Selects responsive typography sizes, avatar sizes, and band heights for 3x3–5x5 cards."""
        if rect.height < 130 or rect.width < 150:
            # Compact 5x5 tier
            return {
                "band_h": 18,
                "band_font": 9,
                "name_font": 11,
                "prof_font": 8,
                "clue_font": 9,
                "line_step": 12,
                "pad_x": 6,
                "avatar_size": 30,
                "avatar_gap": 6,
                "name_gap": 4,
                "prof_gap": 1,
                "divider_gap": 4,
                "box_pad": 4,
            }
        if rect.height < 165 or rect.width < 190:
            # Medium 4x4 tier
            return {
                "band_h": 20,
                "band_font": 10,
                "name_font": 13,
                "prof_font": 9,
                "clue_font": 10,
                "line_step": 13,
                "pad_x": 8,
                "avatar_size": 42,
                "avatar_gap": 8,
                "name_gap": 5,
                "prof_gap": 2,
                "divider_gap": 5,
                "box_pad": 5,
            }
        # Spacious 3x3 tier
        return {
            "band_h": 22,
            "band_font": 11,
            "name_font": 14,
            "prof_font": 10,
            "clue_font": 11,
            "line_step": 16,
            "pad_x": 8,
            "avatar_size": 56,
            "avatar_gap": 10,
            "name_gap": 7,
            "prof_gap": 2,
            "divider_gap": 7,
            "box_pad": 6,
        }

    def _draw_card_avatar(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        name: str,
        *,
        border_color: ColorRGB,
    ) -> None:
        """Draws a procedural geometric character portrait strictly from ``name`` (Boundary 4)."""
        if self._avatar_renderer is not None:
            self._avatar_renderer.draw(
                surface,
                rect,
                name,
                seed=self.avatar_seed,
                bordered=True,
                border_color=border_color,
            )
        else:
            draw_avatar(
                surface,
                rect,
                name,
                seed=self.avatar_seed,
                bordered=True,
                border_color=border_color,
            )

    def _render_card(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        cell_id: Cell,
        name: str,
        profession: str,
        status: Status | None,
        is_revealed: bool,
        clue: Clue | None,
        is_region_highlight: bool,
        is_clue_source: bool = False,
        is_hinted: bool = False,
    ) -> None:
        """Renders an individual character card in Graphic Realism tactical styling."""
        metrics = self._card_typography(rect)
        band_h = metrics["band_h"]
        pad_x = metrics["pad_x"]

        font_band = load_font("mono_bold", metrics["band_font"])
        font_name = load_font("ui_bold", metrics["name_font"])
        font_prof = load_font("mono", metrics["prof_font"])
        font_clue_op = load_font("mono_bold", metrics["clue_font"])
        font_clue = load_font("mono", metrics["clue_font"])

        is_proved = status in ("innocent", "criminal")
        is_face_up = is_revealed or is_proved

        # 1. Card matte surface fill
        card_bg = COLOR_CARD_BG if is_face_up else COLOR_CARD_BACK
        pygame.draw.rect(surface, card_bg, rect, border_radius=CARD_CORNER_RADIUS)

        # 2. Top header band
        band_rect = pygame.Rect(rect.x, rect.y, rect.width, band_h)
        glyph_size = 7 if band_h <= 18 else 8
        if status == "innocent":
            pygame.draw.rect(
                surface,
                COLOR_STATUS_INNOCENT,
                band_rect,
                border_top_left_radius=CARD_CORNER_RADIUS,
                border_top_right_radius=CARD_CORNER_RADIUS,
            )
            coord_surf = font_band.render(cell_id, True, COLOR_INK_DARK)
            tag_surf = font_band.render("INNOCENT", True, COLOR_INK_DARK)
            surface.blit(
                coord_surf,
                coord_surf.get_rect(midleft=(rect.x + pad_x, band_rect.centery)),
            )
            tag_rect = tag_surf.get_rect(midright=(rect.right - pad_x, band_rect.centery))
            surface.blit(tag_surf, tag_rect)
            _draw_status_glyph(
                surface,
                "innocent",
                (tag_rect.left - glyph_size - 2, band_rect.centery),
                COLOR_INK_DARK,
                size=glyph_size,
            )
            outer_border = _COLOR_BORDER_INNOCENT
        elif status == "criminal":
            pygame.draw.rect(
                surface,
                COLOR_STATUS_CRIMINAL,
                band_rect,
                border_top_left_radius=CARD_CORNER_RADIUS,
                border_top_right_radius=CARD_CORNER_RADIUS,
            )
            coord_surf = font_band.render(cell_id, True, _COLOR_WHITE)
            tag_surf = font_band.render("CRIMINAL", True, _COLOR_WHITE)
            surface.blit(
                coord_surf,
                coord_surf.get_rect(midleft=(rect.x + pad_x, band_rect.centery)),
            )
            tag_rect = tag_surf.get_rect(midright=(rect.right - pad_x, band_rect.centery))
            surface.blit(tag_surf, tag_rect)
            _draw_status_glyph(
                surface,
                "criminal",
                (tag_rect.left - glyph_size - 2, band_rect.centery),
                _COLOR_WHITE,
                size=glyph_size,
            )
            outer_border = _COLOR_BORDER_CRIMINAL
        else:
            # Face-down UNSOLVED top strip (strictly zero hidden-status hints — Boundary 4)
            coord_surf = font_band.render(cell_id, True, COLOR_TEXT_SECONDARY)
            tag_surf = font_band.render("[?]", True, COLOR_TEXT_MUTED)
            surface.blit(
                coord_surf,
                coord_surf.get_rect(midleft=(rect.x + pad_x, band_rect.centery)),
            )
            surface.blit(
                tag_surf,
                tag_surf.get_rect(midright=(rect.right - pad_x, band_rect.centery)),
            )
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (rect.x + 1, band_rect.bottom),
                (rect.right - 2, band_rect.bottom),
                width=1,
            )
            outer_border = COLOR_SURFACE_BORDER

        # 3. Identity strip: Procedural Portrait + Character Name & Uppercase Profession
        identity_top = band_rect.bottom + metrics["name_gap"]
        avatar_size = metrics["avatar_size"]
        avatar_gap = metrics["avatar_gap"]
        avatar_rect = pygame.Rect(rect.x + pad_x, identity_top, avatar_size, avatar_size)
        avatar_border = outer_border if is_proved else COLOR_SURFACE_BORDER
        self._draw_card_avatar(surface, avatar_rect, name, border_color=avatar_border)

        text_x = avatar_rect.right + avatar_gap
        max_text_w = max(20, rect.right - pad_x - text_x)

        name_text = _truncate_text(name, font_name, max_text_w)
        name_surf = font_name.render(name_text, True, COLOR_TEXT_PRIMARY)

        prof_surf: pygame.Surface | None = None
        if profession:
            prof_color = COLOR_TEXT_SECONDARY if is_face_up else COLOR_TEXT_MUTED
            prof_text = _truncate_text(profession.upper(), font_prof, max_text_w)
            prof_surf = font_prof.render(prof_text, True, prof_color)

        stack_h = name_surf.get_height() + (
            metrics["prof_gap"] + prof_surf.get_height() if prof_surf is not None else 0
        )
        text_top = identity_top + max(0, (avatar_size - stack_h) // 2)
        surface.blit(name_surf, (text_x, text_top))
        if prof_surf is not None:
            surface.blit(
                prof_surf,
                (text_x, text_top + name_surf.get_height() + metrics["prof_gap"]),
            )
        y_cursor = max(avatar_rect.bottom, text_top + stack_h)

        # 1px structural hairline separating identity from terminal clue / classified slot
        divider_y = y_cursor + metrics["divider_gap"]
        if divider_y < rect.bottom - 18:
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (rect.x + pad_x, divider_y),
                (rect.right - pad_x, divider_y),
                width=1,
            )

        # 4. Recessed #101218 terminal clue box or [ CLASSIFIED ] slot
        box_top = divider_y + metrics["box_pad"]
        box_h = max(16, rect.bottom - box_top - metrics["box_pad"])
        clue_box = pygame.Rect(
            rect.x + pad_x,
            box_top,
            rect.width - pad_x * 2,
            box_h,
        )
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_INSPECTOR,
            clue_box,
            border_radius=CARD_CORNER_RADIUS,
        )
        pygame.draw.rect(
            surface,
            COLOR_CARD_BACK_ACCENT if not is_face_up else COLOR_SURFACE_BORDER,
            clue_box,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )

        if is_revealed and clue is not None:
            raw_lines = format_clue_text(clue)
            max_lines = max(1, (clue_box.height - 8) // metrics["line_step"])
            wrapped = wrap_clue_lines(
                raw_lines,
                font_clue,
                max_width=clue_box.width - 12,
                max_lines=max_lines,
            )
            line_y = clue_box.y + 5
            for text_line, is_op in wrapped:
                use_font = font_clue_op if is_op else font_clue
                line_color = COLOR_ACCENT_CYAN if is_op else COLOR_TEXT_PRIMARY
                line_surf = use_font.render(text_line, True, line_color)
                surface.blit(line_surf, (clue_box.x + 6, line_y))
                line_y += metrics["line_step"]
        else:
            # Subtle centered `+` registration crosshair watermark inside face-down slot
            if not is_face_up:
                wm_size = min(28, max(12, clue_box.height - 14))
                draw_crosshair(
                    surface,
                    clue_box.center,
                    size=wm_size,
                    color=COLOR_CARD_BACK_ACCENT,
                    thickness=1,
                )
            slot_label = "[ PROVED ]" if is_proved else "[ CLASSIFIED ]"
            slot_surf = font_clue.render(slot_label, True, COLOR_TEXT_MUTED)
            surface.blit(slot_surf, slot_surf.get_rect(center=clue_box.center))

        # 5. Base 1px card outline
        pygame.draw.rect(
            surface,
            outer_border,
            rect,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )

        # 6. Clue.region_cells Electric Cyan overlay with 160 ms scan-in & 1.8 s breathing loop (B4)
        if is_region_highlight:
            self._render_clue_region_overlay(surface, rect)

        # Active clue source indicator: crisp 4x4 Acid Lime corner pip drawn above any region wash
        if is_clue_source and is_revealed and clue is not None:
            pip = pygame.Rect(clue_box.right - 8, clue_box.top + 4, 4, 4)
            pygame.draw.rect(surface, COLOR_ACCENT_LIME, pip)

        # 7. Hinted forced cell Acid Lime outline + FORCED micro-tag
        if is_hinted:
            overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            overlay.fill(_COLOR_HINT_WASH)
            surface.blit(overlay, rect.topleft)
            pygame.draw.rect(
                surface,
                COLOR_HINT_BORDER,
                rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
            font_tag = load_font("mono_bold", 9)
            tag_surf = font_tag.render("FORCED", True, COLOR_INK_DARK)
            tag_rect = pygame.Rect(
                rect.right - tag_surf.get_width() - 10,
                rect.top + 3,
                tag_surf.get_width() + 8,
                tag_surf.get_height() + 2,
            )
            pygame.draw.rect(
                surface,
                COLOR_ACCENT_LIME,
                tag_rect,
                border_radius=CARD_CORNER_RADIUS,
            )
            surface.blit(tag_surf, tag_surf.get_rect(center=tag_rect.center))

    def _render_clue_region_overlay(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
    ) -> None:
        """Draws Electric Cyan Clue.region_cells overlay with 160 ms scan-in and 1.8 s breathing."""
        overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        base_wash_a = COLOR_HIGHLIGHT_FILL[3]

        if self._clue_scan_progress < 1.0:
            scan_eased = ease_out_cubic(self._clue_scan_progress)
            scan_y = int(round(scan_eased * max(1, rect.height - 1)))

            # Translucent cyan wash sweeps top-to-bottom behind the active scanline
            wash_h = min(rect.height, scan_y + 1)
            wash_a = max(10, int(round(base_wash_a * max(0.35, scan_eased))))
            pygame.draw.rect(
                overlay,
                (
                    COLOR_HIGHLIGHT_FILL[0],
                    COLOR_HIGHLIGHT_FILL[1],
                    COLOR_HIGHLIGHT_FILL[2],
                    wash_a,
                ),
                pygame.Rect(0, 0, rect.width, wash_h),
            )

            # Soft 2px trail above the crisp 1px horizontal Electric Cyan scanline
            if scan_y >= 2:
                pygame.draw.rect(
                    overlay,
                    (COLOR_ACCENT_CYAN[0], COLOR_ACCENT_CYAN[1], COLOR_ACCENT_CYAN[2], 70),
                    pygame.Rect(1, scan_y - 2, max(1, rect.width - 2), 2),
                )
            pygame.draw.line(
                overlay,
                (COLOR_ACCENT_CYAN[0], COLOR_ACCENT_CYAN[1], COLOR_ACCENT_CYAN[2], 235),
                (1, scan_y),
                (max(1, rect.width - 2), scan_y),
                width=1,
            )

            # Inner 1px border fades 0 -> 255 during scan-in; outer 1px stays razor-sharp
            inner_a = max(0, min(255, int(round(255.0 * scan_eased))))
            if inner_a > 0 and rect.width > 2 and rect.height > 2:
                pygame.draw.rect(
                    overlay,
                    (COLOR_ACCENT_CYAN[0], COLOR_ACCENT_CYAN[1], COLOR_ACCENT_CYAN[2], inner_a),
                    pygame.Rect(1, 1, rect.width - 2, rect.height - 2),
                    width=1,
                    border_radius=CARD_CORNER_RADIUS,
                )
            surface.blit(overlay, rect.topleft)

            pygame.draw.rect(
                surface,
                COLOR_HIGHLIGHT_BORDER,
                rect,
                width=1,
                border_radius=CARD_CORNER_RADIUS,
            )
            dot_color = lerp_color(COLOR_CARD_BG, COLOR_ACCENT_CYAN, max(0.35, scan_eased))
        else:
            # Idle 1.8 s sinusoidal breathing loop (alpha 185..255)
            breathe_a = breathing_alpha(
                self._clue_breathe_elapsed,
                period_s=CLUE_BREATHE_PERIOD_S,
            )
            factor = breathe_a / 255.0
            wash_a = max(12, int(round(base_wash_a * factor)))
            overlay.fill(
                (
                    COLOR_HIGHLIGHT_FILL[0],
                    COLOR_HIGHLIGHT_FILL[1],
                    COLOR_HIGHLIGHT_FILL[2],
                    wash_a,
                )
            )
            surface.blit(overlay, rect.topleft)

            border_color = lerp_color(COLOR_CARD_BG, COLOR_HIGHLIGHT_BORDER, factor)
            pygame.draw.rect(
                surface,
                border_color,
                rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
            dot_color = border_color

        # Crisp 3px Electric Cyan corner targeting dots hugging the inner border
        dot = 3
        inset = 2
        for dx, dy in (
            (rect.left + inset, rect.top + inset),
            (rect.right - inset - dot, rect.top + inset),
            (rect.left + inset, rect.bottom - inset - dot),
            (rect.right - inset - dot, rect.bottom - inset - dot),
        ):
            pygame.draw.rect(surface, dot_color, pygame.Rect(dx, dy, dot, dot))
