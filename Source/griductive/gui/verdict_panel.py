"""Verdict submission controls, dossier inspector, and terminal feedback renderer (§4.1).

Renders the Selected Dossier Inspector (Electric Cyan coordinate eyebrow, Editorial Serif
character display name, tracked uppercase monospace profession, public status pill),
the adjacent dual verdict action bar ([I] INNOCENT / [C] CRIMINAL), and the structured
VerdictFeedback terminal log card distinguishing ACCEPTED, NOT_PROVABLE, and CONTRADICTED
outcomes strictly from PublicState (Boundary 4, DESIGN.md §5.3).
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from griductive.core.contracts import Cell, PublicState, Status, Verdict, VerdictResult
from griductive.gui.avatar import AvatarRenderer, draw_avatar
from griductive.gui.fx import (
    HOVER_DURATION_S,
    REFUSAL_CONTRADICTED_DURATION_S,
    REFUSAL_NOT_PROVABLE_DURATION_S,
    amber_pulse_alpha,
    damped_shake_offset,
    ease_out_cubic,
    lerp_color,
    step_towards,
)
from griductive.gui.primitives import draw_diagonal_stripes, draw_keycap
from griductive.gui.theme import (
    CARD_CORNER_RADIUS,
    COLOR_ACCENT_CYAN,
    COLOR_BTN_CRIMINAL,
    COLOR_BTN_CRIMINAL_HOVER,
    COLOR_BTN_DISABLED,
    COLOR_BTN_DISABLED_BORDER,
    COLOR_BTN_DISABLED_TEXT,
    COLOR_BTN_INNOCENT,
    COLOR_BTN_INNOCENT_HOVER,
    COLOR_BTN_TEXT,
    COLOR_FOOTER_BG,
    COLOR_INK_DARK,
    COLOR_REFUSAL_CONTRADICTED,
    COLOR_REFUSAL_CONTRADICTED_BG,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_REFUSAL_NOT_PROVABLE_BG,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_CRIMINAL_BG,
    COLOR_STATUS_INNOCENT,
    COLOR_STATUS_INNOCENT_BG,
    COLOR_STATUS_UNSOLVED,
    COLOR_SURFACE,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_ELEVATED,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_VERDICT_ACCEPTED,
    COLOR_VERDICT_ACCEPTED_BG,
    CONTROL_CORNER_RADIUS,
    FPS,
    ColorRGB,
    load_font,
)

# Subtle tonal amber stripe for the NOT_PROVABLE header hatch accent (DESIGN.md §5.3)
_COLOR_AMBER_STRIPE: ColorRGB = (228, 158, 0)
_FEEDBACK_HEADER_HEIGHT = 22
_NOT_PROVABLE_STRIPE_BAR_HEIGHT = 5


def _truncate_text(text: str, font: pygame.font.Font, max_width: int) -> str:
    """Truncates a single line with an ellipsis so it never overflows ``max_width``."""
    if max_width <= 8 or font.size(text)[0] <= max_width:
        return text
    ellipsis = "..."
    trimmed = text
    while trimmed and font.size(f"{trimmed}{ellipsis}")[0] > max_width:
        trimmed = trimmed[:-1]
    return f"{trimmed}{ellipsis}" if trimmed else ellipsis


def _render_tracked_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: ColorRGB,
    pos: tuple[int, int],
    max_width: int,
    letter_spacing: int = 1,
) -> None:
    """Renders single-line text with optional letter tracking, clamping cleanly to ``max_width``."""
    if not text:
        return

    if letter_spacing > 0:
        char_widths = [font.size(ch)[0] for ch in text]
        tracked_width = sum(char_widths) + letter_spacing * max(0, len(text) - 1)
        if tracked_width <= max_width:
            x, y = pos
            for ch, w in zip(text, char_widths):
                glyph = font.render(ch, True, color)
                surface.blit(glyph, (x, y))
                x += w + letter_spacing
            return

    fitted = _truncate_text(text, font, max_width)
    surf = font.render(fitted, True, color)
    surface.blit(surf, pos)


def _draw_status_glyph(
    surface: pygame.Surface,
    kind: str,
    center: tuple[int, int],
    color: ColorRGB,
    size: int = 7,
) -> None:
    """Draws a crisp procedural checkmark (accepted/innocent) or X cross (contradicted/criminal)."""
    cx, cy = int(center[0]), int(center[1])
    r = max(3, size // 2)
    if kind in ("accepted", "innocent"):
        pts = (
            (cx - r, cy),
            (cx - r // 3, cy + r - 1),
            (cx + r, cy - r + 1),
        )
        pygame.draw.lines(surface, color, False, pts, width=2)
    elif kind in ("contradicted", "criminal"):
        pygame.draw.line(surface, color, (cx - r + 1, cy - r + 1), (cx + r - 1, cy + r - 1), 2)
        pygame.draw.line(surface, color, (cx + r - 1, cy - r + 1), (cx - r + 1, cy + r - 1), 2)
    else:
        # Crisp procedural exclamation mark (!) for NOT_PROVABLE
        pygame.draw.line(surface, color, (cx, cy - r), (cx, cy + 1), 2)
        pygame.draw.rect(surface, color, pygame.Rect(cx - 1, cy + r - 1, 2, 2))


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
    def header_prefix(self) -> str:
        """Compact symbolic prefix matching DESIGN.md §5.3."""
        if self.verdict == "ACCEPTED":
            return "[✓]"
        if self.verdict == "NOT_PROVABLE":
            return "[!]"
        return "[✕]"

    @property
    def header_label(self) -> str:
        """Full terminal header strip label combining prefix and outcome title."""
        return f"{self.header_prefix} {self.title}"

    @property
    def badge_icon(self) -> str:
        """Visual status badge tag."""
        if self.verdict == "ACCEPTED":
            return "[PROVEN]"
        if self.verdict == "NOT_PROVABLE":
            return "[SPECULATIVE]"
        return "[CONTRADICTION]"

    @property
    def state_note(self) -> str:
        """Concise state transition indicator for the terminal footer."""
        if self.verdict == "ACCEPTED":
            return "CARD REVEALED"
        return "STATE UNCHANGED"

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
            return (
                "Valid logical deduction. Status is permanently marked visible "
                "and clue unlocked."
            )
        if self.verdict == "NOT_PROVABLE":
            return (
                "Insufficient evidence: current clues do not logically force this verdict "
                "(speculative guess rejected). Card stays face-down."
            )
        return (
            "Logical contradiction: current clues formally disprove your claim "
            "against the active knowledge base. Card stays face-down."
        )

    @property
    def color_border(self) -> ColorRGB:
        """Primary semantic stroke/header color matching outcome semantics."""
        if self.verdict == "ACCEPTED":
            return COLOR_VERDICT_ACCEPTED
        if self.verdict == "NOT_PROVABLE":
            return COLOR_REFUSAL_NOT_PROVABLE
        return COLOR_REFUSAL_CONTRADICTED

    @property
    def color_bg(self) -> ColorRGB:
        """Dark surface tint color matching outcome semantics."""
        if self.verdict == "ACCEPTED":
            return COLOR_VERDICT_ACCEPTED_BG
        if self.verdict == "NOT_PROVABLE":
            return COLOR_REFUSAL_NOT_PROVABLE_BG
        return COLOR_REFUSAL_CONTRADICTED_BG

    @property
    def header_ink(self) -> ColorRGB:
        """High-contrast ink color for text on the solid colored header strip."""
        if self.verdict == "CONTRADICTED":
            return COLOR_BTN_TEXT
        return COLOR_INK_DARK


class VerdictPanel:
    """Sidebar interactive dossier inspector, verdict bar, and terminal feedback panel."""

    def __init__(
        self,
        bounds: pygame.Rect,
        *,
        avatar_renderer: AvatarRenderer | None = None,
        avatar_seed: int | str | None = None,
    ) -> None:
        """Initialises the panel bounds and interactive sub-region coordinates.

        Args:
            bounds: The sidebar bounding rectangle allocated for the inspector & verdict UI.
            avatar_renderer: Optional custom ``AvatarRenderer`` for dossier portraits.
            avatar_seed: Optional deterministic seed forwarded to dossier portrait generation.
        """
        self.bounds = bounds
        self._avatar_renderer = avatar_renderer
        self.avatar_seed = avatar_seed
        self.selected_cell: Cell | None = None
        self.last_feedback: VerdictFeedback | None = None

        pad_x = 12
        inner_w = max(80, bounds.width - pad_x * 2)

        # 1. Selected Dossier Inspector card
        self.dossier_rect = pygame.Rect(bounds.x + pad_x, bounds.y + 6, inner_w, 128)

        # 2. Adjacent Dual Verdict Action Bar (44px tall, 4px center gap, 2px radius)
        btn_y = bounds.y + 162
        btn_height = 44
        btn_gap = 4
        btn_width = (inner_w - btn_gap) // 2
        self.btn_innocent_rect = pygame.Rect(
            bounds.x + pad_x,
            btn_y,
            btn_width,
            btn_height,
        )
        self.btn_criminal_rect = pygame.Rect(
            bounds.x + pad_x + btn_width + btn_gap,
            btn_y,
            inner_w - btn_width - btn_gap,
            btn_height,
        )

        # 3. Structured VerdictFeedback Terminal Card
        box_y = btn_y + btn_height + 12
        avail_h = bounds.bottom - box_y - 6
        box_height = min(236, max(160, avail_h))
        self.feedback_rect = pygame.Rect(bounds.x + pad_x, box_y, inner_w, box_height)
        self.feedback_header_rect = pygame.Rect(
            self.feedback_rect.x,
            self.feedback_rect.y,
            self.feedback_rect.width,
            _FEEDBACK_HEADER_HEIGHT,
        )

        # Mechanical-optical animation states (DESIGN.md §6)
        self._feedback_anim_verdict: Verdict | None = None
        self._feedback_anim_progress: float = 1.0
        self._hover_progress: dict[str, float] = {"innocent": 0.0, "criminal": 0.0}
        self._hover_driven: bool = False

    def set_selected_cell(self, cell: Cell | None) -> None:
        """Sets or clears the currently selected cell."""
        self.selected_cell = cell

    def set_feedback(self, feedback: VerdictFeedback | None) -> None:
        """Updates the latest verdict outcome feedback and triggers refusal micro-animation."""
        self.last_feedback = feedback
        if feedback is not None and feedback.verdict in ("NOT_PROVABLE", "CONTRADICTED"):
            self._feedback_anim_verdict = feedback.verdict
            self._feedback_anim_progress = 0.0
        else:
            self._feedback_anim_verdict = None
            self._feedback_anim_progress = 1.0

    def is_feedback_animating(self) -> bool:
        """Returns True while a refusal feedback animation (pulse or shake) is active."""
        return (
            self._feedback_anim_verdict is not None
            and self._feedback_anim_progress < 1.0
        )

    def feedback_shake_offset(self) -> int:
        """Returns current horizontal shake offset ``dx`` (non-zero only for ``CONTRADICTED``)."""
        if (
            self._feedback_anim_verdict == "CONTRADICTED"
            and self._feedback_anim_progress < 1.0
        ):
            return damped_shake_offset(self._feedback_anim_progress, amplitude=5.0, cycles=3.0)
        return 0

    def feedback_border_alpha(self) -> int:
        """Returns current feedback card border alpha (140..255 pulse for ``NOT_PROVABLE``)."""
        if (
            self._feedback_anim_verdict == "NOT_PROVABLE"
            and self._feedback_anim_progress < 1.0
        ):
            return amber_pulse_alpha(self._feedback_anim_progress, min_alpha=140, max_alpha=255)
        return 255

    def hover_progress(self, key: str) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'innocent'`` or ``'criminal'``."""
        return self._hover_progress.get(key, 0.0)

    def update_animations(
        self,
        dt: float = 1.0 / FPS,
        mouse_pos: tuple[int, int] | None = None,
        can_submit: bool | None = None,
    ) -> None:
        """Deterministically advances refusal micro-feedback and 70 ms button hover transitions."""
        elapsed = max(0.0, float(dt))

        # 1. Refusal micro-feedback (220 ms amber pulse / 240 ms crimson damped shake)
        if self._feedback_anim_verdict is not None and self._feedback_anim_progress < 1.0:
            dur = (
                REFUSAL_NOT_PROVABLE_DURATION_S
                if self._feedback_anim_verdict == "NOT_PROVABLE"
                else REFUSAL_CONTRADICTED_DURATION_S
            )
            self._feedback_anim_progress = min(1.0, self._feedback_anim_progress + elapsed / dur)
            if self._feedback_anim_progress >= 1.0:
                self._feedback_anim_verdict = None

        # 2. Crisp 70 ms hover transitions on dual verdict buttons
        if mouse_pos is not None:
            self._hover_driven = True
            allow = True if can_submit is None else bool(can_submit)
            hover_step = elapsed / HOVER_DURATION_S if HOVER_DURATION_S > 0 else 1.0
            inno_target = 1.0 if (allow and self.btn_innocent_rect.collidepoint(mouse_pos)) else 0.0
            crim_target = 1.0 if (allow and self.btn_criminal_rect.collidepoint(mouse_pos)) else 0.0
            self._hover_progress["innocent"] = step_towards(
                self._hover_progress["innocent"],
                inno_target,
                hover_step,
            )
            self._hover_progress["criminal"] = step_towards(
                self._hover_progress["criminal"],
                crim_target,
                hover_step,
            )

    def finish_animations(self) -> None:
        """Immediately completes all active refusal and hover animations."""
        self._feedback_anim_verdict = None
        self._feedback_anim_progress = 1.0
        self._hover_progress["innocent"] = 0.0
        self._hover_progress["criminal"] = 0.0
        self._hover_driven = False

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
        *,
        allow_submit: bool = True,
    ) -> None:
        """Draws the dossier inspector, dual verdict bar, and terminal feedback log."""
        self._render_selected_details(surface, state)
        self._render_action_buttons(surface, state, mouse_pos, allow_submit=allow_submit)
        self._render_feedback_box(surface)

    def _render_selected_details(
        self,
        surface: pygame.Surface,
        state: PublicState,
    ) -> None:
        """Renders the Selected Dossier Inspector strictly from PublicState (Boundary 4)."""
        box = self.dossier_rect
        pygame.draw.rect(surface, COLOR_SURFACE, box, border_radius=CARD_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            COLOR_SURFACE_BORDER,
            box,
            width=1,
            border_radius=CARD_CORNER_RADIUS,
        )

        font_eyebrow = load_font("mono_bold", 10)
        font_name = load_font("serif", 24)
        font_name_idle = load_font("serif", 22)
        font_prof = load_font("mono_medium", 10)
        font_label = load_font("mono", 9)
        font_pill = load_font("mono_bold", 10)

        pad = 10

        if self.selected_cell is None:
            eyebrow = font_eyebrow.render("TARGET // STANDBY", True, COLOR_TEXT_MUTED)
            surface.blit(eyebrow, (box.x + pad, box.y + 10))

            idle_name = font_name_idle.render("No Target", True, COLOR_TEXT_MUTED)
            surface.blit(idle_name, (box.x + pad, box.y + 28))

            sub = font_label.render("SELECT A CARD ON THE BOARD", True, COLOR_TEXT_MUTED)
            surface.blit(sub, (box.x + pad, box.y + 64))

            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (box.x + pad, box.y + 86),
                (box.right - pad, box.y + 86),
                width=1,
            )
            self._render_status_row(
                surface,
                box,
                pad,
                font_label=font_label,
                font_pill=font_pill,
                label="STANDBY",
                bg_color=COLOR_BTN_DISABLED,
                border_color=COLOR_BTN_DISABLED_BORDER,
                text_color=COLOR_TEXT_MUTED,
                glyph_kind=None,
            )
            return

        # Character identity strictly from PublicState.cells
        cell_info = next((c for c in state.cells if c.id == self.selected_cell), None)
        name = cell_info.name if cell_info else self.selected_cell
        prof = cell_info.profession if cell_info else ""

        # Public status strictly from PublicState.proved (zero hidden-status leakage)
        proved_dict = dict(state.proved)
        proved_status = proved_dict.get(self.selected_cell)

        # Dossier tactical portrait on top-right (derived solely from public name — Boundary 4)
        avatar_size = 62
        avatar_rect = pygame.Rect(
            box.right - pad - avatar_size,
            box.y + 12,
            avatar_size,
            avatar_size,
        )
        avatar_border = (
            COLOR_STATUS_INNOCENT
            if proved_status == "innocent"
            else COLOR_STATUS_CRIMINAL
            if proved_status == "criminal"
            else COLOR_SURFACE_BORDER
        )
        if self._avatar_renderer is not None:
            self._avatar_renderer.draw(
                surface,
                avatar_rect,
                name,
                seed=self.avatar_seed,
                bordered=True,
                border_color=avatar_border,
            )
        else:
            draw_avatar(
                surface,
                avatar_rect,
                name,
                seed=self.avatar_seed,
                bordered=True,
                border_color=avatar_border,
            )

        text_max_w = max(60, avatar_rect.left - (box.x + pad) - 8)

        # 1. Eyebrow: TARGET // CELL <COORD> in Electric Cyan
        eyebrow_surf = font_eyebrow.render(
            f"TARGET // CELL {self.selected_cell}",
            True,
            COLOR_ACCENT_CYAN,
        )
        surface.blit(eyebrow_surf, (box.x + pad, box.y + 10))

        # 2. Editorial Serif display name (Playfair Display 24px)
        fitted_name = _truncate_text(name, font_name, text_max_w)
        name_surf = font_name.render(fitted_name, True, COLOR_TEXT_PRIMARY)
        surface.blit(name_surf, (box.x + pad, box.y + 26))

        # 3. Tracked uppercase JetBrains Mono profession
        if prof:
            _render_tracked_text(
                surface,
                prof.upper(),
                font_prof,
                COLOR_TEXT_SECONDARY,
                (box.x + pad, box.y + 62),
                max_width=text_max_w,
                letter_spacing=1,
            )

        # Structural 1px divider
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (box.x + pad, box.y + 86),
            (box.right - pad, box.y + 86),
            width=1,
        )

        # 4. Public status pill (UNSOLVED, INNOCENT, or CRIMINAL)
        if proved_status == "innocent":
            self._render_status_row(
                surface,
                box,
                pad,
                font_label=font_label,
                font_pill=font_pill,
                label="INNOCENT",
                bg_color=COLOR_STATUS_INNOCENT_BG,
                border_color=COLOR_STATUS_INNOCENT,
                text_color=COLOR_STATUS_INNOCENT,
                glyph_kind="innocent",
            )
        elif proved_status == "criminal":
            self._render_status_row(
                surface,
                box,
                pad,
                font_label=font_label,
                font_pill=font_pill,
                label="CRIMINAL",
                bg_color=COLOR_STATUS_CRIMINAL_BG,
                border_color=COLOR_STATUS_CRIMINAL,
                text_color=COLOR_STATUS_CRIMINAL,
                glyph_kind="criminal",
            )
        else:
            self._render_status_row(
                surface,
                box,
                pad,
                font_label=font_label,
                font_pill=font_pill,
                label="[?] UNSOLVED",
                bg_color=COLOR_SURFACE_ELEVATED,
                border_color=COLOR_STATUS_UNSOLVED,
                text_color=COLOR_TEXT_SECONDARY,
                glyph_kind=None,
            )

    def _render_status_row(
        self,
        surface: pygame.Surface,
        box: pygame.Rect,
        pad: int,
        font_label: pygame.font.Font,
        font_pill: pygame.font.Font,
        label: str,
        bg_color: ColorRGB,
        border_color: ColorRGB,
        text_color: ColorRGB,
        glyph_kind: str | None,
    ) -> None:
        """Draws the dossier bottom STATUS label and public status pill."""
        row_cy = box.y + 106
        lbl_surf = font_label.render("STATUS", True, COLOR_TEXT_MUTED)
        surface.blit(lbl_surf, lbl_surf.get_rect(midleft=(box.x + pad, row_cy)))

        text_surf = font_pill.render(label, True, text_color)
        glyph_space = 14 if glyph_kind is not None else 0
        pill_w = text_surf.get_width() + glyph_space + 14
        pill_h = 22
        pill_rect = pygame.Rect(0, 0, pill_w, pill_h)
        pill_rect.midright = (box.right - pad, row_cy)

        pygame.draw.rect(surface, bg_color, pill_rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            border_color,
            pill_rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )

        if glyph_kind is not None:
            _draw_status_glyph(
                surface,
                glyph_kind,
                (pill_rect.x + 11, pill_rect.centery),
                text_color,
                size=7,
            )
            text_rect = text_surf.get_rect(midleft=(pill_rect.x + 20, pill_rect.centery))
        else:
            text_rect = text_surf.get_rect(center=pill_rect.center)
        surface.blit(text_surf, text_rect)

    def _render_action_buttons(
        self,
        surface: pygame.Surface,
        state: PublicState,
        mouse_pos: tuple[int, int],
        *,
        allow_submit: bool = True,
    ) -> None:
        """Renders the adjacent [I] INNOCENT and [C] CRIMINAL dual verdict action bar."""
        font_prompt = load_font("mono_bold", 10)
        font_state = load_font("mono", 9)
        font_btn = load_font("ui_bold", 12)

        proved_dict = dict(state.proved)
        can_submit = (
            allow_submit
            and self.selected_cell is not None
            and self.selected_cell in state.unsolved
            and self.selected_cell not in proved_dict
        )

        # Prompt header line
        prompt_y = self.btn_innocent_rect.y - 18
        prompt_color = COLOR_TEXT_SECONDARY if can_submit else COLOR_TEXT_MUTED
        prompt_surf = font_prompt.render("SUBMIT VERDICT", True, prompt_color)
        surface.blit(prompt_surf, (self.btn_innocent_rect.x, prompt_y))

        state_text = "READY" if can_submit else "LOCKED"
        state_color = COLOR_ACCENT_CYAN if can_submit else COLOR_TEXT_MUTED
        state_surf = font_state.render(state_text, True, state_color)
        surface.blit(
            state_surf,
            state_surf.get_rect(
                midright=(self.btn_criminal_rect.right, prompt_y + prompt_surf.get_height() // 2),
            ),
        )

        # Left — [I] INNOCENT (Signal Mint)
        inno_hover = can_submit and self.btn_innocent_rect.collidepoint(mouse_pos)
        if not can_submit:
            self._hover_progress["innocent"] = 0.0
            inno_bg = COLOR_BTN_DISABLED
            inno_border = COLOR_BTN_DISABLED_BORDER
            inno_text = COLOR_BTN_DISABLED_TEXT
            inno_cap_bg = COLOR_SURFACE_BORDER
            inno_cap_text = COLOR_BTN_DISABLED_TEXT
        else:
            inno_t = (
                ease_out_cubic(self._hover_progress["innocent"])
                if self._hover_driven
                else (1.0 if inno_hover else 0.0)
            )
            inno_bg = lerp_color(COLOR_BTN_INNOCENT, COLOR_BTN_INNOCENT_HOVER, inno_t)
            inno_border = COLOR_STATUS_INNOCENT
            inno_text = lerp_color(COLOR_STATUS_INNOCENT, COLOR_INK_DARK, inno_t)
            inno_cap_bg = lerp_color(COLOR_STATUS_INNOCENT, COLOR_INK_DARK, inno_t)
            inno_cap_text = lerp_color(COLOR_INK_DARK, COLOR_STATUS_INNOCENT, inno_t)

        self._draw_verdict_button(
            surface,
            rect=self.btn_innocent_rect,
            key_label="I",
            text_label="INNOCENT",
            font=font_btn,
            bg_color=inno_bg,
            border_color=inno_border,
            text_color=inno_text,
            cap_bg=inno_cap_bg,
            cap_text=inno_cap_text,
        )

        # Right — [C] CRIMINAL (Signal Crimson)
        crim_hover = can_submit and self.btn_criminal_rect.collidepoint(mouse_pos)
        if not can_submit:
            self._hover_progress["criminal"] = 0.0
            crim_bg = COLOR_BTN_DISABLED
            crim_border = COLOR_BTN_DISABLED_BORDER
            crim_text = COLOR_BTN_DISABLED_TEXT
            crim_cap_bg = COLOR_SURFACE_BORDER
            crim_cap_text = COLOR_BTN_DISABLED_TEXT
        else:
            crim_t = (
                ease_out_cubic(self._hover_progress["criminal"])
                if self._hover_driven
                else (1.0 if crim_hover else 0.0)
            )
            crim_bg = lerp_color(COLOR_BTN_CRIMINAL, COLOR_BTN_CRIMINAL_HOVER, crim_t)
            crim_border = COLOR_STATUS_CRIMINAL
            crim_text = lerp_color(COLOR_STATUS_CRIMINAL, COLOR_BTN_TEXT, crim_t)
            crim_cap_bg = lerp_color(COLOR_STATUS_CRIMINAL, COLOR_INK_DARK, crim_t)
            crim_cap_text = lerp_color(COLOR_BTN_TEXT, COLOR_STATUS_CRIMINAL, crim_t)

        self._draw_verdict_button(
            surface,
            rect=self.btn_criminal_rect,
            key_label="C",
            text_label="CRIMINAL",
            font=font_btn,
            bg_color=crim_bg,
            border_color=crim_border,
            text_color=crim_text,
            cap_bg=crim_cap_bg,
            cap_text=crim_cap_text,
        )

    def _draw_verdict_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        key_label: str,
        text_label: str,
        font: pygame.font.Font,
        bg_color: ColorRGB,
        border_color: ColorRGB,
        text_color: ColorRGB,
        cap_bg: ColorRGB,
        cap_text: ColorRGB,
    ) -> None:
        """Draws a single tactical verdict button with embedded inverted keycap."""
        pygame.draw.rect(surface, bg_color, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(
            surface,
            border_color,
            rect,
            width=1,
            border_radius=CONTROL_CORNER_RADIUS,
        )

        lbl_surf = font.render(text_label, True, text_color)
        cap_w = 16
        gap = 6
        total_w = cap_w + gap + lbl_surf.get_width()
        start_x = rect.centerx - total_w // 2

        draw_keycap(
            surface,
            (start_x, rect.centery - 8),
            key_label,
            bg_color=cap_bg,
            text_color=cap_text,
            height=16,
            min_width=cap_w,
            padding_x=4,
            font_size=10,
        )
        lbl_rect = lbl_surf.get_rect(midleft=(start_x + cap_w + gap, rect.centery))
        surface.blit(lbl_surf, lbl_rect)

    def _render_feedback_box(self, surface: pygame.Surface) -> None:
        """Renders the structured VerdictFeedback terminal log card (§4.1, DESIGN.md §5.3, §6.2)."""
        shake_dx = self.feedback_shake_offset()
        box_rect = self.feedback_rect.move(shake_dx, 0)
        hdr_rect = self.feedback_header_rect.move(shake_dx, 0)

        font_hdr = load_font("mono_bold", 10)
        font_msg = load_font("mono_bold", 10)
        font_body = load_font("mono", 10)
        font_meta = load_font("mono_bold", 9)

        # Base pitch-black terminal container (#0D0E12)
        pygame.draw.rect(surface, COLOR_FOOTER_BG, box_rect, border_radius=CARD_CORNER_RADIUS)

        if self.last_feedback is None:
            pygame.draw.rect(
                surface,
                COLOR_SURFACE_ELEVATED,
                hdr_rect,
                border_top_left_radius=CARD_CORNER_RADIUS,
                border_top_right_radius=CARD_CORNER_RADIUS,
            )
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (hdr_rect.left, hdr_rect.bottom),
                (hdr_rect.right, hdr_rect.bottom),
                width=1,
            )
            hdr_surf = font_hdr.render("> VERDICT LOG // STANDBY", True, COLOR_TEXT_MUTED)
            surface.blit(hdr_surf, hdr_surf.get_rect(midleft=(hdr_rect.x + 8, hdr_rect.centery)))

            tip_lines = (
                "> Verdict engine ready.",
                "> Accepted verdicts reveal clues.",
                "> Unjustified guesses are refused.",
            )
            y = hdr_rect.bottom + 14
            for line in tip_lines:
                tip_surf = font_body.render(line, True, COLOR_TEXT_MUTED)
                surface.blit(tip_surf, (box_rect.x + 10, y))
                y += font_body.get_linesize() + 4

            pygame.draw.rect(
                surface,
                COLOR_SURFACE_BORDER,
                box_rect,
                width=1,
                border_radius=CARD_CORNER_RADIUS,
            )
            return

        fb = self.last_feedback

        # 1. Solid 22px colored status header strip
        if fb.verdict == "NOT_PROVABLE":
            draw_diagonal_stripes(
                surface,
                hdr_rect,
                stripe_color=_COLOR_AMBER_STRIPE,
                bg_color=fb.color_border,
                stride=12,
                stripe_width=4,
            )
        else:
            pygame.draw.rect(
                surface,
                fb.color_border,
                hdr_rect,
                border_top_left_radius=CARD_CORNER_RADIUS,
                border_top_right_radius=CARD_CORNER_RADIUS,
            )

        # Procedural bracketed status glyph + uppercase outcome title
        self._render_feedback_header_label(surface, hdr_rect, fb, font_hdr)

        # Subtle diagonal amber hazard accent bar directly beneath NOT_PROVABLE header
        content_top = hdr_rect.bottom + 8
        if fb.verdict == "NOT_PROVABLE":
            stripe_bar = pygame.Rect(
                box_rect.x + 1,
                hdr_rect.bottom,
                box_rect.width - 2,
                _NOT_PROVABLE_STRIPE_BAR_HEIGHT,
            )
            draw_diagonal_stripes(
                surface,
                stripe_bar,
                stripe_color=COLOR_REFUSAL_NOT_PROVABLE,
                bg_color=COLOR_REFUSAL_NOT_PROVABLE_BG,
                stride=10,
                stripe_width=4,
            )
            content_top = stripe_bar.bottom + 8

        # 2. Primary verdict summary message
        footer_h = 22
        footer_rect = pygame.Rect(
            box_rect.x + 1,
            box_rect.bottom - footer_h - 1,
            box_rect.width - 2,
            footer_h,
        )

        msg_rect = pygame.Rect(
            box_rect.x + 10,
            content_top,
            box_rect.width - 20,
            max(20, footer_rect.top - content_top - 4),
        )
        after_msg_y = self._render_wrapped_text(
            surface,
            text=fb.message,
            rect=msg_rect,
            font=font_msg,
            color=COLOR_TEXT_PRIMARY,
        )

        # Thin hairline between summary message and monospace explanation
        divider_y = after_msg_y + 4
        if divider_y + 16 < footer_rect.top:
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (box_rect.x + 10, divider_y),
                (box_rect.right - 10, divider_y),
                width=1,
            )
            exp_top = divider_y + 6
            exp_rect = pygame.Rect(
                box_rect.x + 10,
                exp_top,
                box_rect.width - 20,
                max(14, footer_rect.top - exp_top - 4),
            )
            self._render_wrapped_text(
                surface,
                text=fb.explanation,
                rect=exp_rect,
                font=font_body,
                color=COLOR_TEXT_SECONDARY,
            )

        # 3. Tinted semantic footer bar with badge tag & state transition note
        pygame.draw.rect(surface, fb.color_bg, footer_rect)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (footer_rect.left, footer_rect.top),
            (footer_rect.right, footer_rect.top),
            width=1,
        )
        badge_surf = font_meta.render(fb.badge_icon, True, fb.color_border)
        surface.blit(
            badge_surf,
            badge_surf.get_rect(midleft=(footer_rect.x + 8, footer_rect.centery)),
        )
        note_surf = font_meta.render(fb.state_note, True, COLOR_TEXT_MUTED)
        surface.blit(
            note_surf,
            note_surf.get_rect(midright=(footer_rect.right - 8, footer_rect.centery)),
        )

        # Outer semantic container border (pulses 255 -> 140 -> 255 for NOT_PROVABLE)
        border_alpha = self.feedback_border_alpha()
        border_color = lerp_color(COLOR_FOOTER_BG, fb.color_border, border_alpha / 255.0)
        border_w = 2 if (fb.verdict == "NOT_PROVABLE" and self.is_feedback_animating()) else 1
        pygame.draw.rect(
            surface,
            border_color,
            box_rect,
            width=border_w,
            border_radius=CARD_CORNER_RADIUS,
        )

    def _render_feedback_header_label(
        self,
        surface: pygame.Surface,
        hdr_rect: pygame.Rect,
        fb: VerdictFeedback,
        font: pygame.font.Font,
    ) -> None:
        """Draws ``[✓] VERDICT ACCEPTED`` / ``[!] REFUSAL: ...`` / ``[✕] REFUSAL: ...`` cleanly."""
        ink = fb.header_ink
        x = hdr_rect.x + 8
        cy = hdr_rect.centery

        # Bracketed status glyph (native ASCII `[!]` for NOT_PROVABLE; procedural ✓/✕ otherwise)
        if fb.verdict == "NOT_PROVABLE":
            prefix_surf = font.render("[!]", True, ink)
            surface.blit(prefix_surf, prefix_surf.get_rect(midleft=(x, cy)))
            x += prefix_surf.get_width() + 5
        else:
            open_surf = font.render("[", True, ink)
            close_surf = font.render("]", True, ink)
            surface.blit(open_surf, open_surf.get_rect(midleft=(x, cy)))
            x += open_surf.get_width()

            glyph_kind = "accepted" if fb.verdict == "ACCEPTED" else "contradicted"
            glyph_slot_w = 9
            _draw_status_glyph(surface, glyph_kind, (x + glyph_slot_w // 2, cy), ink, size=7)
            x += glyph_slot_w

            surface.blit(close_surf, close_surf.get_rect(midleft=(x, cy)))
            x += close_surf.get_width() + 5

        max_title_w = max(20, hdr_rect.right - x - 6)
        title_text = _truncate_text(fb.title, font, max_title_w)
        title_surf = font.render(title_text, True, ink)
        surface.blit(title_surf, title_surf.get_rect(midleft=(x, cy)))

    def _render_wrapped_text(
        self,
        surface: pygame.Surface,
        text: str,
        rect: pygame.Rect,
        font: pygame.font.Font,
        color: ColorRGB,
    ) -> int:
        """Wraps text within ``rect`` and returns the final bottom y-coordinate drawn."""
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
        return y
