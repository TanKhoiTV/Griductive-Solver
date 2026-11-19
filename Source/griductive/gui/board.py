"""Board renderer for the Griductive GUI (§4.1, Boundary 1, Boundary 4).

Renders the puzzle grid, coordinate axes, character cards, statuses, and clues
strictly from PublicState, with no access to hidden state or solver logic.
Supports visual card flip animations upon clue revelation (§4.1, Issue #48).
"""

from __future__ import annotations

import pygame

from griductive.core.contracts import Cell, Clue, PublicState, Status
from griductive.gui.clue_view import format_clue_text
from griductive.gui.theme import (
    CARD_CORNER_RADIUS,
    CARD_PADDING,
    COLOR_BG,
    COLOR_CARD_BACK,
    COLOR_CARD_BACK_ACCENT,
    COLOR_CARD_BG,
    COLOR_CARD_BORDER,
    COLOR_HEADER_BG,
    COLOR_HIGHLIGHT_BORDER,
    COLOR_HIGHLIGHT_FILL,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_CRIMINAL_BG,
    COLOR_STATUS_INNOCENT,
    COLOR_STATUS_INNOCENT_BG,
    COLOR_STATUS_UNSOLVED,
    COLOR_STATUS_UNSOLVED_BG,
    COLOR_TEXT_ACCENT,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    GRID_HEADER_SIZE,
    GRID_LEFT_MARGIN,
    GRID_TOP_MARGIN,
)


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
        self._fonts_initialized = False
        self._font_header: pygame.font.Font | None = None
        self._font_name: pygame.font.Font | None = None
        self._font_detail: pygame.font.Font | None = None
        self._font_badge: pygame.font.Font | None = None

    def _init_fonts(self) -> None:
        """Initialises fonts once Pygame font module is ready."""
        if self._fonts_initialized:
            return
        if not pygame.font.get_init():
            pygame.font.init()

        # Use system fonts with clean sans-serif fallbacks
        self._font_header = pygame.font.SysFont("dejavusans,arial,helvetica", 15, bold=True)
        self._font_name = pygame.font.SysFont("dejavusans,arial,helvetica", 14, bold=True)
        self._font_detail = pygame.font.SysFont("dejavusans,arial,helvetica", 11)
        self._font_badge = pygame.font.SysFont("dejavusans,arial,helvetica", 10, bold=True)
        self._fonts_initialized = True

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
    ) -> None:
        """Renders the full puzzle board from PublicState alone.

        Args:
            surface: Target Pygame drawing surface.
            state: Current PublicState.
            highlight_cells: Optional set of cell ids to visually emphasize.
            selected_cell: Optional cell id currently focused/selected.
        """
        self._init_fonts()
        n = state.n
        self.calculate_layout(n)

        highlight_cells = highlight_cells or set()
        proved_dict: dict[Cell, Status] = dict(state.proved)
        revealed_dict: dict[Cell, Clue] = {rc.cell: rc.clue for rc in state.revealed}

        # 1. Draw Grid Coordinate Headers (§4.1: columns A-Z, rows 1-N)
        self._render_headers(surface, n)

        # 2. Draw Cards
        info_dict = {c.id: c for c in state.cells}
        for cell_id, rect in self._cell_rects.items():
            info = info_dict.get(cell_id)
            status = proved_dict.get(cell_id)
            clue = revealed_dict.get(cell_id)
            is_revealed = cell_id in revealed_dict
            is_highlighted = cell_id in highlight_cells
            is_selected = cell_id == selected_cell

            if cell_id in self._flip_animations:
                # 3D-like horizontal squeeze and expand flip animation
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
                    is_highlighted=is_highlighted,
                    is_selected=is_selected,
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
                    is_highlighted=is_highlighted,
                    is_selected=is_selected,
                )

        # Advance animation ticks
        self.update_animations()

    def _render_headers(self, surface: pygame.Surface, n: int) -> None:
        """Draws column letter headers and row number headers."""
        assert self._font_header is not None

        # Column letters (A, B, C...)
        for col in range(n):
            col_letter = chr(ord("A") + col)
            first_cell_id = f"{col_letter}1"
            cell_rect = self._cell_rects.get(first_cell_id)
            if cell_rect:
                header_rect = pygame.Rect(
                    cell_rect.x,
                    self.bounds.y,
                    cell_rect.width,
                    GRID_HEADER_SIZE - 4,
                )
                pygame.draw.rect(
                    surface,
                    COLOR_HEADER_BG,
                    header_rect,
                    border_radius=4,
                )
                text_surf = self._font_header.render(col_letter, True, COLOR_TEXT_ACCENT)
                text_rect = text_surf.get_rect(center=header_rect.center)
                surface.blit(text_surf, text_rect)

        # Row numbers (1, 2, 3...)
        for row in range(1, n + 1):
            row_str = str(row)
            first_cell_id = f"A{row}"
            cell_rect = self._cell_rects.get(first_cell_id)
            if cell_rect:
                header_rect = pygame.Rect(
                    self.bounds.x,
                    cell_rect.y,
                    GRID_HEADER_SIZE - 4,
                    cell_rect.height,
                )
                pygame.draw.rect(
                    surface,
                    COLOR_HEADER_BG,
                    header_rect,
                    border_radius=4,
                )
                text_surf = self._font_header.render(row_str, True, COLOR_TEXT_ACCENT)
                text_rect = text_surf.get_rect(center=header_rect.center)
                surface.blit(text_surf, text_rect)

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
        is_highlighted: bool,
        is_selected: bool = False,
    ) -> None:
        """Renders an individual character card on the board."""
        assert self._font_name is not None
        assert self._font_detail is not None
        assert self._font_badge is not None

        # Background fill
        card_bg = COLOR_CARD_BG if is_revealed else COLOR_CARD_BACK
        pygame.draw.rect(surface, card_bg, rect, border_radius=CARD_CORNER_RADIUS)

        # Face-down visual decoration
        if not is_revealed:
            inner_rect = rect.inflate(-10, -10)
            pygame.draw.rect(
                surface,
                COLOR_CARD_BACK_ACCENT,
                inner_rect,
                width=1,
                border_radius=CARD_CORNER_RADIUS - 2,
            )

        # 1. Top bar: Coordinate pill & Status badge
        coord_surf = self._font_badge.render(cell_id, True, COLOR_TEXT_ACCENT)
        surface.blit(coord_surf, (rect.x + 8, rect.y + 8))

        # Status badge
        if status == "criminal":
            badge_text = "CRIMINAL"
            badge_color = COLOR_STATUS_CRIMINAL
            badge_bg = COLOR_STATUS_CRIMINAL_BG
        elif status == "innocent":
            badge_text = "INNOCENT"
            badge_color = COLOR_STATUS_INNOCENT
            badge_bg = COLOR_STATUS_INNOCENT_BG
        else:
            badge_text = "UNSOLVED"
            badge_color = COLOR_STATUS_UNSOLVED
            badge_bg = COLOR_STATUS_UNSOLVED_BG

        badge_surf = self._font_badge.render(badge_text, True, badge_color)
        badge_w = badge_surf.get_width() + 10
        badge_h = badge_surf.get_height() + 4
        badge_rect = pygame.Rect(
            rect.right - badge_w - 6,
            rect.y + 6,
            badge_w,
            badge_h,
        )
        pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=4)
        pygame.draw.rect(surface, badge_color, badge_rect, width=1, border_radius=4)
        surface.blit(badge_surf, (badge_rect.x + 5, badge_rect.y + 2))

        # 2. Character Name & Profession (§4.1)
        name_surf = self._font_name.render(name, True, COLOR_TEXT_PRIMARY)
        surface.blit(name_surf, (rect.x + 8, rect.y + 30))

        if profession:
            prof_surf = self._font_detail.render(profession, True, COLOR_TEXT_MUTED)
            surface.blit(prof_surf, (rect.x + 8, rect.y + 48))

        # 3. Clue Box or Face-Down Indicator
        clue_box = pygame.Rect(
            rect.x + 6,
            rect.y + 68,
            rect.width - 12,
            rect.height - 74,
        )
        pygame.draw.rect(surface, COLOR_BG, clue_box, border_radius=4)

        if is_revealed and clue is not None:
            # Render revealed clue lines
            lines = format_clue_text(clue)
            y_offset = clue_box.y + 6
            for idx, line in enumerate(lines):
                line_color = COLOR_TEXT_ACCENT if idx == 0 else COLOR_TEXT_PRIMARY
                text_surf = self._font_detail.render(line, True, line_color)
                surface.blit(text_surf, (clue_box.x + 6, y_offset))
                y_offset += 16
        else:
            # Face-down indicator
            back_msg = self._font_detail.render("[ FACE DOWN ]", True, COLOR_TEXT_MUTED)
            text_rect = back_msg.get_rect(center=clue_box.center)
            surface.blit(back_msg, text_rect)

        # 4. Highlight & Selection Outlines (§4.1, Issue #49)
        if is_highlighted:
            # Semi-transparent gold highlight overlay for clue region
            overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            overlay.fill(COLOR_HIGHLIGHT_FILL)
            surface.blit(overlay, (rect.x, rect.y))
            # Glowing gold border
            pygame.draw.rect(
                surface,
                COLOR_HIGHLIGHT_BORDER,
                rect,
                width=3,
                border_radius=CARD_CORNER_RADIUS,
            )
            # If also the selected source card, draw inner focus frame
            if is_selected:
                inner_rect = rect.inflate(-6, -6)
                pygame.draw.rect(
                    surface,
                    COLOR_TEXT_ACCENT,
                    inner_rect,
                    width=2,
                    border_radius=CARD_CORNER_RADIUS - 2,
                )
        elif is_selected:
            # Active card focus selection border
            pygame.draw.rect(
                surface,
                COLOR_TEXT_ACCENT,
                rect,
                width=2,
                border_radius=CARD_CORNER_RADIUS,
            )
        else:
            pygame.draw.rect(
                surface,
                COLOR_CARD_BORDER,
                rect,
                width=1,
                border_radius=CARD_CORNER_RADIUS,
            )
