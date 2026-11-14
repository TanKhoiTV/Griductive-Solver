"""Verdict submission controls and rejection feedback renderer (§4.1).

Lets the user accuse a character of being CRIMINAL or clear them as INNOCENT,
and visibly distinguishes between ACCEPTED, NOT_PROVABLE, and CONTRADICTED outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from griductive.core.contracts import Cell, PublicState, Status, Verdict, VerdictResult
from griductive.gui.theme import (
    COLOR_BG,
    COLOR_BTN_CRIMINAL,
    COLOR_BTN_CRIMINAL_HOVER,
    COLOR_BTN_DISABLED,
    COLOR_BTN_DISABLED_TEXT,
    COLOR_BTN_INNOCENT,
    COLOR_BTN_INNOCENT_HOVER,
    COLOR_BTN_TEXT,
    COLOR_REFUSAL_CONTRADICTED,
    COLOR_REFUSAL_CONTRADICTED_BG,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_REFUSAL_NOT_PROVABLE_BG,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_INNOCENT,
    COLOR_STATUS_UNSOLVED,
    COLOR_SURFACE_BORDER,
    COLOR_TEXT_ACCENT,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_VERDICT_ACCEPTED,
    COLOR_VERDICT_ACCEPTED_BG,
)


@dataclass(frozen=True)
class VerdictFeedback:
    """Feedback payload generated after a verdict submission (§4.1)."""

    cell: Cell
    character_name: str
    status: Status
    verdict: Verdict

    @property
    def title(self) -> str:
        """Category header indicating the outcome."""
        if self.verdict == "ACCEPTED":
            return "VERDICT ACCEPTED"
        if self.verdict == "NOT_PROVABLE":
            return "REFUSAL: NOT PROVABLE"
        return "REFUSAL: CONTRADICTED"

    @property
    def badge_icon(self) -> str:
        """Visual icon tag."""
        if self.verdict == "ACCEPTED":
            return "[PROVEN]"
        if self.verdict == "NOT_PROVABLE":
            return "[SPECULATIVE]"
        return "[CONTRADICTION]"

    @property
    def message(self) -> str:
        """Primary summary message."""
        target = f"{self.character_name} ({self.cell})"
        st_upper = self.status.upper()
        if self.verdict == "ACCEPTED":
            return f"{target} is proven {st_upper}!"
        if self.verdict == "NOT_PROVABLE":
            return f"Cannot prove {target} is {st_upper}."
        return f"Clues disprove {target} is {st_upper}!"

    @property
    def explanation(self) -> str:
        """Pedagogical explanation distinguishing the two refusal reasons (§4.1)."""
        if self.verdict == "ACCEPTED":
            return "Valid logical deduction! Status is permanently marked visible."
        if self.verdict == "NOT_PROVABLE":
            return (
                "Insufficient evidence: You could not have known this yet — no logical trail "
                "forces this status. Game state unchanged, card stays face-down."
            )
        return (
            "Logical contradiction! The current clues formally disprove your claim "
            "(a real inference is waiting). Game state unchanged, card stays face-down."
        )

    @property
    def color_border(self) -> tuple[int, int, int]:
        """Border color matching outcome semantics."""
        if self.verdict == "ACCEPTED":
            return COLOR_VERDICT_ACCEPTED
        if self.verdict == "NOT_PROVABLE":
            return COLOR_REFUSAL_NOT_PROVABLE
        return COLOR_REFUSAL_CONTRADICTED

    @property
    def color_bg(self) -> tuple[int, int, int]:
        """Background fill color matching outcome semantics."""
        if self.verdict == "ACCEPTED":
            return COLOR_VERDICT_ACCEPTED_BG
        if self.verdict == "NOT_PROVABLE":
            return COLOR_REFUSAL_NOT_PROVABLE_BG
        return COLOR_REFUSAL_CONTRADICTED_BG


class VerdictPanel:
    """Sidebar interactive panel for verdict submission and refusal display."""

    def __init__(self, bounds: pygame.Rect) -> None:
        """Initialises the panel bounds and button coordinates.

        Args:
            bounds: The sidebar bounding rectangle.
        """
        self.bounds = bounds
        self.selected_cell: Cell | None = None
        self.last_feedback: VerdictFeedback | None = None

        # Interactive button rects
        btn_width = (bounds.width - 24) // 2
        btn_height = 36
        btn_y = bounds.y + 160
        self.btn_innocent_rect = pygame.Rect(bounds.x + 10, btn_y, btn_width, btn_height)
        self.btn_criminal_rect = pygame.Rect(
            bounds.x + 14 + btn_width,
            btn_y,
            btn_width,
            btn_height,
        )

        # Lazy-loaded fonts
        self._font_header: pygame.font.Font | None = None
        self._font_bold: pygame.font.Font | None = None
        self._font_regular: pygame.font.Font | None = None
        self._font_small: pygame.font.Font | None = None

    def _init_fonts(self) -> None:
        """Initialises system typography for the verdict panel."""
        if self._font_header is not None:
            return
        if not pygame.font.get_init():
            pygame.font.init()
        self._font_header = pygame.font.SysFont("dejavusans,arial,helvetica", 13, bold=True)
        self._font_bold = pygame.font.SysFont("dejavusans,arial,helvetica", 12, bold=True)
        self._font_regular = pygame.font.SysFont("dejavusans,arial,helvetica", 11)
        self._font_small = pygame.font.SysFont("dejavusans,arial,helvetica", 10)

    def set_selected_cell(self, cell: Cell | None) -> None:
        """Sets or clears the currently selected cell."""
        self.selected_cell = cell

    def set_feedback(self, feedback: VerdictFeedback | None) -> None:
        """Updates the latest verdict outcome feedback."""
        self.last_feedback = feedback

    def create_feedback(
        self,
        cell: Cell,
        character_name: str,
        status: Status,
        result: VerdictResult,
    ) -> VerdictFeedback:
        """Creates and sets feedback from a VerdictResult."""
        feedback = VerdictFeedback(
            cell=cell,
            character_name=character_name,
            status=status,
            verdict=result.verdict,
        )
        self.set_feedback(feedback)
        return feedback

    def handle_click(
        self,
        pos: tuple[int, int],
        is_unsolved: bool,
    ) -> Status | None:
        """Processes mouse clicks on verdict submission buttons.

        Args:
            pos: Mouse position (x, y).
            is_unsolved: True if selected cell is currently unsolved.

        Returns:
            Status to submit ("innocent" or "criminal"), or None if no button clicked or disabled.
        """
        if not is_unsolved or self.selected_cell is None:
            return None

        if self.btn_innocent_rect.collidepoint(pos):
            return "innocent"
        if self.btn_criminal_rect.collidepoint(pos):
            return "criminal"
        return None

    def handle_key(
        self,
        key: int,
        is_unsolved: bool,
    ) -> Status | None:
        """Processes keyboard shortcuts ('I' for Innocent, 'C' for Criminal).

        Args:
            key: Pygame key constant.
            is_unsolved: True if selected cell is currently unsolved.

        Returns:
            Status to submit ("innocent" or "criminal"), or None if unhandled.
        """
        if not is_unsolved or self.selected_cell is None:
            return None

        if key in (pygame.K_i, ord("i"), ord("I")):
            return "innocent"
        if key in (pygame.K_c, ord("c"), ord("C")):
            return "criminal"
        return None

    def render(
        self,
        surface: pygame.Surface,
        state: PublicState,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Draws the verdict controls and refusal message box to the surface."""
        self._init_fonts()
        assert self._font_header is not None
        assert self._font_bold is not None
        assert self._font_regular is not None
        assert self._font_small is not None

        # 1. Section Header
        hdr_surf = self._font_header.render("SUBMIT VERDICT (§4.1)", True, COLOR_TEXT_ACCENT)
        surface.blit(hdr_surf, (self.bounds.x + 10, self.bounds.y + 12))

        # 2. Selected Cell Details
        self._render_selected_details(surface, state)

        # 3. Action Buttons
        self._render_action_buttons(surface, state, mouse_pos)

        # 4. Verdict Outcome Feedback Box (§4.1: distinguishing NOT_PROVABLE vs CONTRADICTED)
        self._render_feedback_box(surface)

    def _render_selected_details(
        self,
        surface: pygame.Surface,
        state: PublicState,
    ) -> None:
        """Renders information for the currently selected cell."""
        assert self._font_bold is not None
        assert self._font_regular is not None
        assert self._font_small is not None

        detail_box = pygame.Rect(
            self.bounds.x + 10,
            self.bounds.y + 36,
            self.bounds.width - 20,
            72,
        )
        pygame.draw.rect(surface, COLOR_BG, detail_box, border_radius=6)
        pygame.draw.rect(surface, COLOR_SURFACE_BORDER, detail_box, width=1, border_radius=6)

        if self.selected_cell is None:
            msg = self._font_regular.render("No card selected.", True, COLOR_TEXT_MUTED)
            sub = self._font_small.render(
                "Click an unsolved card to accuse.",
                True,
                COLOR_TEXT_MUTED,
            )
            surface.blit(msg, (detail_box.x + 10, detail_box.y + 16))
            surface.blit(sub, (detail_box.x + 10, detail_box.y + 36))
            return

        # Find character info
        cell_info = next((c for c in state.cells if c.id == self.selected_cell), None)
        name = cell_info.name if cell_info else self.selected_cell
        prof = cell_info.profession if cell_info else ""

        # Status
        proved_dict = dict(state.proved)
        is_proved = self.selected_cell in proved_dict
        st = proved_dict.get(self.selected_cell)

        # Line 1: Cell + Name
        title_text = f"Card {self.selected_cell}: {name}"
        title_surf = self._font_bold.render(title_text, True, COLOR_TEXT_PRIMARY)
        surface.blit(title_surf, (detail_box.x + 8, detail_box.y + 8))

        # Line 2: Profession
        if prof:
            prof_surf = self._font_small.render(f"Profession: {prof}", True, COLOR_TEXT_MUTED)
            surface.blit(prof_surf, (detail_box.x + 8, detail_box.y + 28))

        # Line 3: Status state
        if is_proved and st:
            st_color = COLOR_STATUS_INNOCENT if st == "innocent" else COLOR_STATUS_CRIMINAL
            st_text = f"Status: PROVEN {st.upper()}"
        else:
            st_color = COLOR_STATUS_UNSOLVED
            st_text = "Status: UNPROVEN (Face-Down)"

        st_surf = self._font_bold.render(st_text, True, st_color)
        surface.blit(st_surf, (detail_box.x + 8, detail_box.y + 48))

    def _render_action_buttons(
        self,
        surface: pygame.Surface,
        state: PublicState,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Renders the INNOCENT and CRIMINAL verdict submission buttons."""
        assert self._font_bold is not None
        assert self._font_small is not None

        proved_dict = dict(state.proved)
        can_submit = (
            self.selected_cell is not None
            and self.selected_cell in state.unsolved
            and self.selected_cell not in proved_dict
        )

        prompt_text = (
            "Call character allegiance:"
            if can_submit
            else "Select unsolved card to call:"
        )
        prompt_surf = self._font_small.render(prompt_text, True, COLOR_TEXT_MUTED)
        surface.blit(prompt_surf, (self.bounds.x + 10, self.bounds.y + 116))

        # --- Innocent Button ---
        inno_hover = can_submit and self.btn_innocent_rect.collidepoint(mouse_pos)
        if can_submit:
            inno_bg = COLOR_BTN_INNOCENT_HOVER if inno_hover else COLOR_BTN_INNOCENT
            inno_text_color = COLOR_BTN_TEXT
        else:
            inno_bg = COLOR_BTN_DISABLED
            inno_text_color = COLOR_BTN_DISABLED_TEXT

        pygame.draw.rect(surface, inno_bg, self.btn_innocent_rect, border_radius=6)
        inno_lbl = self._font_bold.render("INNOCENT (I)", True, inno_text_color)
        inno_rect = inno_lbl.get_rect(center=self.btn_innocent_rect.center)
        surface.blit(inno_lbl, inno_rect)

        # --- Criminal Button ---
        crim_hover = can_submit and self.btn_criminal_rect.collidepoint(mouse_pos)
        if can_submit:
            crim_bg = COLOR_BTN_CRIMINAL_HOVER if crim_hover else COLOR_BTN_CRIMINAL
            crim_text_color = COLOR_BTN_TEXT
        else:
            crim_bg = COLOR_BTN_DISABLED
            crim_text_color = COLOR_BTN_DISABLED_TEXT

        pygame.draw.rect(surface, crim_bg, self.btn_criminal_rect, border_radius=6)
        crim_lbl = self._font_bold.render("CRIMINAL (C)", True, crim_text_color)
        crim_rect = crim_lbl.get_rect(center=self.btn_criminal_rect.center)
        surface.blit(crim_lbl, crim_rect)

    def _render_feedback_box(self, surface: pygame.Surface) -> None:
        """Renders the outcome of the latest verdict submission (§4.1)."""
        assert self._font_header is not None
        assert self._font_bold is not None
        assert self._font_regular is not None
        assert self._font_small is not None

        box_y = self.bounds.y + 210
        box_height = 140
        box_rect = pygame.Rect(self.bounds.x + 10, box_y, self.bounds.width - 20, box_height)

        if self.last_feedback is None:
            # Subtle placeholder
            pygame.draw.rect(surface, COLOR_BG, box_rect, border_radius=6)
            pygame.draw.rect(surface, COLOR_SURFACE_BORDER, box_rect, width=1, border_radius=6)
            tip1 = self._font_small.render("Verdict Engine Ready.", True, COLOR_TEXT_MUTED)
            tip2 = self._font_small.render(
                "Accepted verdicts reveal clues.",
                True,
                COLOR_TEXT_MUTED,
            )
            tip3 = self._font_small.render(
                "Unjustified verdicts are refused.",
                True,
                COLOR_TEXT_MUTED,
            )
            surface.blit(tip1, (box_rect.x + 10, box_rect.y + 24))
            surface.blit(tip2, (box_rect.x + 10, box_rect.y + 46))
            surface.blit(tip3, (box_rect.x + 10, box_rect.y + 68))
            return

        fb = self.last_feedback

        # Colored panel with distinct border
        pygame.draw.rect(surface, fb.color_bg, box_rect, border_radius=6)
        pygame.draw.rect(surface, fb.color_border, box_rect, width=2, border_radius=6)

        # Header tag & title
        title_surf = self._font_bold.render(fb.title, True, fb.color_border)
        surface.blit(title_surf, (box_rect.x + 10, box_rect.y + 8))

        # Main message
        msg_surf = self._font_bold.render(fb.message, True, COLOR_TEXT_PRIMARY)
        surface.blit(msg_surf, (box_rect.x + 10, box_rect.y + 30))

        # Educational detail wrapped to box width
        self._render_wrapped_text(
            surface,
            text=fb.explanation,
            rect=pygame.Rect(box_rect.x + 10, box_rect.y + 54, box_rect.width - 16, 76),
            font=self._font_small,
            color=COLOR_TEXT_PRIMARY,
        )

    def _render_wrapped_text(
        self,
        surface: pygame.Surface,
        text: str,
        rect: pygame.Rect,
        font: pygame.font.Font,
        color: tuple[int, int, int],
    ) -> None:
        """Wraps text within the specified rectangle."""
        words = text.split(" ")
        lines: list[str] = []
        current_line: list[str] = []

        for word in words:
            test_line = " ".join(current_line + [word])
            if font.size(test_line)[0] <= rect.width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [word]
        if current_line:
            lines.append(" ".join(current_line))

        y = rect.y
        line_height = font.get_linesize()
        for line in lines:
            if y + line_height > rect.bottom:
                break
            txt_surf = font.render(line, True, color)
            surface.blit(txt_surf, (rect.x, y))
            y += line_height
