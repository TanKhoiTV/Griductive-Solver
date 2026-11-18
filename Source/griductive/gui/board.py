"""Tactical board and character card renderer for Griductive GUI (§4.1, DESIGN.md §5.2, B4).

Renders the N x N puzzle grid, tracked monospace coordinate axes, Graphic Realism
face-down/face-up character cards, Electric Cyan clue-region highlights, Acid Lime
forced-hint markers, and the 4-corner stark white selection reticle strictly from
PublicState — with zero access to hidden state or solver logic.
"""

from __future__ import annotations

import pygame

from griductive.core.contracts import Cell, Clue, PublicState, Status
from griductive.gui.clue_view import format_clue_text, wrap_clue_lines
from griductive.gui.primitives import draw_crosshair, draw_reticle
from griductive.gui.theme import (
    CARD_CORNER_RADIUS,
    CARD_PADDING,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_CARD_BACK,
    COLOR_CARD_BACK_ACCENT,
    COLOR_CARD_BG,
    COLOR_HIGHLIGHT_BORDER,
    COLOR_HIGHLIGHT_FILL,
    COLOR_HINT_BORDER,
    COLOR_INK_DARK,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_INNOCENT,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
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

    def __init__(self, rect: pygame.Rect | None = None) -> None:
        """Initialises board layout bounds.

        Args:
            rect: Bounding rectangle on the screen allocated for the grid board.
        """
        self.bounds = rect or pygame.Rect(
            GRID_LEFT_MARGIN,
            GRID_TOP_MARGIN,
            720,
            600,
        )
        self._cell_rects: dict[Cell, pygame.Rect] = {}
        self._flip_animations: dict[Cell, float] = {}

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
        """Initiates a visual card flip animation for the specified cell (§4.1, Issue #48)."""
        self._flip_animations[cell] = 0.0

    def is_card_flipping(self, cell: Cell) -> bool:
        """Returns True if the card at cell is currently animating its flip."""
        return cell in self._flip_animations

    def finish_animations(self) -> None:
        """Immediately completes all active card flip animations."""
        self._flip_animations.clear()

    def update_animations(self, step: float = 0.08) -> None:
        """Advances active card flip animations by a progress step."""
        completed: list[Cell] = []
        for cell, progress in self._flip_animations.items():
            new_prog = progress + step
            if new_prog >= 1.0:
                completed.append(cell)
            else:
                self._flip_animations[cell] = new_prog
        for cell in completed:
            del self._flip_animations[cell]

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
    ) -> None:
        """Renders the full puzzle board from PublicState alone.

        Args:
            surface: Target Pygame drawing surface.
            state: Current PublicState.
            highlight_cells: Optional set of cell ids to highlight (from ``Clue.region_cells``).
            selected_cell: Optional cell id currently focused/selected.
            hint_cell: Optional forced cell id highlighted by the Hint control.
            clue_source_cell: Optional revealed cell id whose clue region is actively highlighted.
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

        # 1. Draw tracked monospace coordinate axes with active column/row highlight
        self._render_headers(surface, n, selected_cell=selected_cell)

        # 2. Draw N x N character cards
        for cell_id, rect in self._cell_rects.items():
            info = info_dict.get(cell_id)
            status = proved_dict.get(cell_id)
            clue = revealed_dict.get(cell_id)
            is_revealed = cell_id in revealed_dict
            is_hinted = cell_id == hint_cell
            is_clue_source = cell_id == active_clue_source and is_revealed
            is_region_highlight = (
                cell_id in highlight_cells
                and not is_hinted
                and not plain_unsolved_selection
            )

            if cell_id in self._flip_animations:
                progress = self._flip_animations[cell_id]
                scale = abs(1.0 - 2.0 * progress)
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
                scaled_w = max(2, int(rect.width * scale))
                scaled_surf = pygame.transform.scale(card_surf, (scaled_w, rect.height))
                dest_rect = scaled_surf.get_rect(center=rect.center)
                surface.blit(scaled_surf, dest_rect)
            else:
                self._render_card(
                    surface,
                    rect=rect,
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

        # 3. Draw stark white 4-corner selection reticle on top of cards & gutters
        if selected_cell is not None:
            sel_rect = self._cell_rects.get(selected_cell)
            if sel_rect is not None:
                arm = 8 if sel_rect.width < 150 else 10
                draw_reticle(surface, sel_rect, arm=arm, thickness=2, padding=2)

        # Advance deterministic flip animation ticks
        self.update_animations()

    def _render_headers(
        self,
        surface: pygame.Surface,
        n: int,
        selected_cell: Cell | None = None,
    ) -> None:
        """Draws tracked monospace axis headers (A.., 1..) with centered 4px ticks."""
        font_axis = load_font("mono_bold", 12)
        active_col, active_row = _split_cell_coord(selected_cell)

        # Column letters (A, B, C...)
        for col in range(n):
            col_letter = chr(ord("A") + col)
            cell_rect = self._cell_rects.get(f"{col_letter}1")
            if cell_rect is None:
                continue

            is_active = col_letter == active_col
            label_color = COLOR_TEXT_PRIMARY if is_active else COLOR_TEXT_SECONDARY
            tick_color = COLOR_ACCENT_LIME if is_active else COLOR_SURFACE_BORDER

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
            label_color = COLOR_TEXT_PRIMARY if is_active else COLOR_TEXT_SECONDARY
            tick_color = COLOR_ACCENT_LIME if is_active else COLOR_SURFACE_BORDER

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
        """Selects responsive typography sizes and band heights for 3x3, 4x4, and 5x5 cards."""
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
                "name_gap": 3,
                "prof_gap": 1,
                "divider_gap": 3,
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
                "line_step": 14,
                "pad_x": 8,
                "name_gap": 4,
                "prof_gap": 2,
                "divider_gap": 4,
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
            "name_gap": 6,
            "prof_gap": 2,
            "divider_gap": 6,
            "box_pad": 6,
        }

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

        # 3. Identity strip: Character Name & Uppercase Profession
        max_text_w = rect.width - pad_x * 2
        y_cursor = band_rect.bottom + metrics["name_gap"]
        name_text = _truncate_text(name, font_name, max_text_w)
        name_surf = font_name.render(name_text, True, COLOR_TEXT_PRIMARY)
        surface.blit(name_surf, (rect.x + pad_x, y_cursor))
        y_cursor += name_surf.get_height() + metrics["prof_gap"]

        if profession:
            prof_color = COLOR_TEXT_SECONDARY if is_face_up else COLOR_TEXT_MUTED
            prof_text = _truncate_text(profession.upper(), font_prof, max_text_w)
            prof_surf = font_prof.render(prof_text, True, prof_color)
            surface.blit(prof_surf, (rect.x + pad_x, y_cursor))
            y_cursor += prof_surf.get_height()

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

        # 6. Clue.region_cells Electric Cyan overlay (Boundary 4)
        if is_region_highlight:
            overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            overlay.fill(COLOR_HIGHLIGHT_FILL)
            surface.blit(overlay, rect.topleft)
            pygame.draw.rect(
                surface,
                COLOR_HIGHLIGHT_BORDER,
                rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
            # Crisp 3px Electric Cyan corner targeting dots hugging the inner border
            dot = 3
            inset = 2
            for dx, dy in (
                (rect.left + inset, rect.top + inset),
                (rect.right - inset - dot, rect.top + inset),
                (rect.left + inset, rect.bottom - inset - dot),
                (rect.right - inset - dot, rect.bottom - inset - dot),
            ):
                pygame.draw.rect(surface, COLOR_ACCENT_CYAN, pygame.Rect(dx, dy, dot, dot))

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
