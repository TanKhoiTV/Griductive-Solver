"""Graphic Realism start menu screen for Griductive Solver (DESIGN.md §5.5, §6).

Renders the full-viewport tactical title screen shown at game launch with:
- Condensed Swiss-poster ``GRIDUCTIVE // SOLVER`` identity, ``DEDUCTION SYSTEM // DPLL-SAT``
  eyebrow, Editorial Serif subtitle, and bottom-left grid-aligned tagline.
- Focusable ``START`` (hero Acid Lime CTA) and ``EXIT`` (tactical crimson-accented control)
  options supporting mouse hover/press/click and keyboard navigation (``↑/↓``, ``W/S``,
  ``Enter``, ``Space``, ``Esc``).
- Complete deterministic 60 FPS mechanical-optical animation suite:
  - ``2.4 s`` slow, strictly sequential boot-reveal choreography where each stage finishes
    cleanly before the next begins: (1) progressive left-to-right ``GRIDUCTIVE`` title
    reveal, (2) subheading & rules glide-in, (3) ``START`` then ``EXIT`` entering smoothly
    from top to bottom, and (4) calm settle of the right-wing matrix card, bottom-left
    tagline, and utility footer.
  - ``70 ms`` hover blend, inner micro-slide & rail expansion, ``280 ms`` smooth optical
    hover sheen, ``120 ms`` 4-corner bracket reticle lock-on snap, tactile press recoil,
    and ``180 ms`` optical click/confirm perimeter pulse.
  - Calm ambient life: ``120 ms`` quantized ``7x7`` pixel-matrix heartbeat, ``1.8 s`` live
    status pip breathing, and ``2.4 s`` minimalist 3×3 deduction patrol with cyan scanline.
- Minimalist right-wing architectural focal card with generous whitespace, restrained 3×3
  logic matrix, and airy 2-column Swiss typographic telemetry.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic`` and zero
inspection of hidden puzzle state).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import pygame

from griductive.gui.fx import (
    AUTO_SOLVE_TICK_S,
    BUTTON_PRESS_PULSE_DURATION_S,
    BUTTON_SHEEN_DURATION_S,
    CLUE_BREATHE_PERIOD_S,
    CLUE_SCAN_DURATION_S,
    HOVER_DURATION_S,
    MENU_INTRO_DURATION_S,
    MENU_MATRIX_CYCLE_S,
    RETICLE_SNAP_DURATION_S,
    breathing_alpha,
    ease_out_cubic,
    ease_out_expo,
    lerp,
    lerp_color,
    lerp_rect,
    step_towards,
    sub_progress,
)
from griductive.gui.primitives import (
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
    COLOR_FOOTER_BG,
    COLOR_GRID_CROSSHAIR,
    COLOR_HEADER_BG,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_CRIMINAL_BG,
    COLOR_STATUS_INNOCENT,
    COLOR_STATUS_INNOCENT_BG,
    COLOR_STRIPE_ALT,
    COLOR_STRIPE_BASE,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_ELEVATED,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    CONTROL_CORNER_RADIUS,
    FPS,
    ColorRGB,
    load_font,
)

MenuAction = Literal["start", "exit"]

EYEBROW_TEXT: str = "DEDUCTION SYSTEM // DPLL-SAT"
BOTTOM_TAGLINE_TEXT: str = "Everything Is Here It Can Be Said That Nothing Is Here Too"

_MENU_ACTIONS: tuple[MenuAction, ...] = ("start", "exit")
_TOP_BAR_HEIGHT = 48
_RIGHT_WING_WIDTH = 400
_LEFT_CONTENT_X = 72
_RETICLE_START_PADDING = 6
_RETICLE_END_PADDING = 2
_MATRIX_SNAP_DURATION_S = 0.160
# Purely decorative 3x3 coordinates cycled calmly in the minimalist right-wing matrix
_MATRIX_PATROL_CELLS: tuple[tuple[int, int], ...] = (
    (0, 2),  # C1
    (1, 1),  # B2
    (1, 0),  # A2
    (0, 1),  # B1
)
_MATRIX_INNOCENT_CELLS: frozenset[tuple[int, int]] = frozenset({(0, 0)})
_MATRIX_CRIMINAL_CELLS: frozenset[tuple[int, int]] = frozenset({(1, 2)})

# Strict non-overlapping sequential intro windows across MENU_INTRO_DURATION_S (2.4 s):
# Stage 1 (Title) completes -> Stage 2 (Subheading) completes -> Stage 3 (Buttons top-to-bottom)
# completes -> Stage 4 (Right matrix card, bottom-left tagline & footer) settles calmly.
_TITLE_WINDOW: tuple[float, float] = (0.00, 0.30)
_SUBHEADING_WINDOW: tuple[float, float] = (0.33, 0.56)
_BUTTONS_WINDOW: tuple[float, float] = (0.59, 0.83)
_BTN_START_WINDOW: tuple[float, float] = (0.61, 0.72)
_BTN_EXIT_WINDOW: tuple[float, float] = (0.72, 0.83)
_INTRO_STATE_FILENAME: str = "menu_state.json"


def default_intro_state_path() -> Path:
    """Returns the per-user config path persisting whether the Start Menu intro was seen."""
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "GriductiveSolver" / _INTRO_STATE_FILENAME
        return Path.home() / ".griductive_solver" / _INTRO_STATE_FILENAME

    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else (Path.home() / ".config")
    return base / "griductive-solver" / _INTRO_STATE_FILENAME


def load_intro_seen(path: Path | None = None) -> bool:
    """Reads persisted ``intro_seen`` state from disk, defaulting safely to ``False``."""
    target = path if path is not None else default_intro_state_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    return isinstance(raw, dict) and bool(raw.get("intro_seen", False))


def save_intro_seen(seen: bool = True, path: Path | None = None) -> bool:
    """Persists ``intro_seen`` flag to disk cleanly, returning True on success."""
    target = path if path is not None else default_intro_state_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"intro_seen": bool(seen)}, indent=2)
        target.write_text(payload, encoding="utf-8")
    except OSError:
        return False
    return True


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


def _blit_reveal_ltr(
    target: pygame.Surface,
    surf: pygame.Surface,
    pos: tuple[int, int] | pygame.Rect,
    progress: float,
    *,
    feather_px: int = 18,
) -> None:
    """Progressively reveals ``surf`` from left to right with a smooth soft leading edge."""
    if progress <= 0.0:
        return
    if progress >= 1.0:
        target.blit(surf, pos)
        return

    w, h = surf.get_size()
    if w <= 0 or h <= 0:
        return

    feather = max(1, min(int(feather_px), w))
    # Leading edge travels from 0 to w + feather so the tail finishes at full 100% opacity
    edge_x = int(round(progress * (w + feather)))
    solid_end = max(0, min(w, edge_x - feather))
    fade_end = max(0, min(w, edge_x))
    if fade_end <= 0:
        return

    masked = pygame.Surface((w, h), pygame.SRCALPHA)
    masked.blit(surf, (0, 0))
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    if solid_end > 0:
        mask.fill((255, 255, 255, 255), pygame.Rect(0, 0, solid_end, h))
    for x in range(solid_end, fade_end):
        frac = 1.0 - ((x - (edge_x - feather)) / float(feather))
        a = max(0, min(255, int(round(frac * 255.0))))
        pygame.draw.line(mask, (255, 255, 255, a), (x, 0), (x, h - 1))
    masked.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    target.blit(masked, pos)


class StartMenu:
    """Full-viewport Graphic Realism start menu with Start and Exit options."""

    def __init__(
        self,
        viewport: pygame.Rect,
        *,
        skip_intro: bool = False,
        on_intro_seen: Callable[[], None] | None = None,
    ) -> None:
        """Initialises the start menu layout and deterministic animation state.

        Args:
            viewport: Full window rectangle.
            skip_intro: When True (e.g. intro already seen in a prior launch), opens directly
                in the settled state with ``intro_progress == 1.0``.
            on_intro_seen: Optional callback invoked once when the opening intro is marked seen.
        """
        self.viewport = viewport.copy()
        self._selected_index: int = 0
        self._intro_seen: bool = bool(skip_intro)
        self._intro_progress: float = 1.0 if skip_intro else 0.0
        self._on_intro_seen: Callable[[], None] | None = on_intro_seen
        self._hover_progress: dict[MenuAction, float] = {"start": 0.0, "exit": 0.0}
        self._sheen_progress: dict[MenuAction, float] = {"start": 1.0, "exit": 1.0}
        self._prev_hovered: dict[MenuAction, bool] = {"start": False, "exit": False}
        self._hover_driven: bool = False
        self._last_mouse_pos: tuple[int, int] | None = None

        # Pointer press recoil & 140 ms optical click/confirm pulse state
        self._pressed_action: MenuAction | None = None
        self._click_pulse_action: MenuAction | None = None
        self._click_pulse_progress: float = 1.0

        # 120 ms quantized pixel-matrix heartbeat clock & continuous ambient clock
        self._loader_clock_s: float = 0.0
        self._loader_phase: int = 0
        self._ambient_clock_s: float = 0.0

        # Calm ambient deduction patrol across the minimalist 3x3 schematic
        self._matrix_clock_s: float = 0.0
        self._matrix_patrol_index: int = 0
        self._matrix_prev_index: int = 0
        self._matrix_snap_progress: float = 1.0
        self._matrix_scan_progress: float = 1.0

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
        self.tagline_rect = pygame.Rect(0, 0, 0, 0)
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

        # Minimalist Obsidian focal card centered inside the right wing with generous whitespace
        card_w = min(304, max(220, self.right_wing_rect.width - 96))
        card_h = min(452, max(340, self.right_wing_rect.height - 228))
        self.dossier_card_rect = pygame.Rect(0, 0, card_w, card_h)
        self.dossier_card_rect.center = self.right_wing_rect.center

        schem_side = max(160, card_w - 56)
        self.schematic_rect = pygame.Rect(
            self.dossier_card_rect.centerx - schem_side // 2,
            self.dossier_card_rect.top + 56,
            schem_side,
            schem_side,
        )

        # Primary START & EXIT command buttons on the left stage
        btn_x = self.left_stage_rect.left + _LEFT_CONTENT_X
        btn_w = min(380, max(260, self.left_stage_rect.width - 144))
        btn_h = 56
        btn_gap = 14
        start_y = self.left_stage_rect.top + 412

        self.btn_start_rect = pygame.Rect(btn_x, start_y, btn_w, btn_h)
        self.btn_exit_rect = pygame.Rect(btn_x, start_y + btn_h + btn_gap, btn_w, btn_h)

        # Bottom-left tagline aligned cleanly to the Swiss-grid content axis & stage padding
        tagline_w = max(240, self.left_stage_rect.width - _LEFT_CONTENT_X - 48)
        tagline_h = 18
        self.tagline_rect = pygame.Rect(
            btn_x,
            self.left_stage_rect.bottom - 44,
            tagline_w,
            tagline_h,
        )

    def _button_rect_for_index(self, index: int) -> pygame.Rect:
        return self.btn_start_rect if index == 0 else self.btn_exit_rect

    def _action_at(self, pos: tuple[int, int]) -> MenuAction | None:
        if self.btn_start_rect.collidepoint(pos):
            return "start"
        if self.btn_exit_rect.collidepoint(pos):
            return "exit"
        return None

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
        """Normalized sequential menu boot-reveal progress ``0.0 -> 1.0`` (2.4 s)."""
        return self._intro_progress

    @property
    def intro_seen(self) -> bool:
        """Returns True once the one-time opening intro animation has been observed."""
        return self._intro_seen

    @property
    def title_reveal_progress(self) -> float:
        """Stage 1 normalized progress ``0.0 -> 1.0`` (Title left-to-right reveal)."""
        return sub_progress(self._intro_progress, *_TITLE_WINDOW)

    @property
    def subheading_reveal_progress(self) -> float:
        """Stage 2 normalized progress ``0.0 -> 1.0`` (Subheading reveal after Title)."""
        return sub_progress(self._intro_progress, *_SUBHEADING_WINDOW)

    @property
    def buttons_reveal_progress(self) -> float:
        """Stage 3 normalized progress ``0.0 -> 1.0`` (Buttons top-to-bottom after Subheading)."""
        return sub_progress(self._intro_progress, *_BUTTONS_WINDOW)

    @property
    def start_button_reveal_progress(self) -> float:
        """Stage 3a normalized progress ``0.0 -> 1.0`` for ``START`` entering top-to-bottom."""
        return sub_progress(self._intro_progress, *_BTN_START_WINDOW)

    @property
    def exit_button_reveal_progress(self) -> float:
        """Stage 3b normalized progress ``0.0 -> 1.0`` for ``EXIT`` entering top-to-bottom."""
        return sub_progress(self._intro_progress, *_BTN_EXIT_WINDOW)

    @property
    def loader_phase(self) -> int:
        """Current integer phase driving the quantized ``7x7`` pixel-matrix loader."""
        return self._loader_phase

    @property
    def pressed_action(self) -> MenuAction | None:
        """Button currently depressed via pointer press, or ``None``."""
        return self._pressed_action

    @property
    def click_pulse_progress(self) -> float:
        """Normalized progress ``0.0 -> 1.0`` of the active button click/confirm pulse."""
        return self._click_pulse_progress

    @property
    def matrix_patrol_index(self) -> int:
        """Index into the calm ambient 3×3 schematic lock-on patrol sequence."""
        return self._matrix_patrol_index

    def is_animating(self) -> bool:
        """Returns True while intro choreography, reticle snap, or click pulse is active."""
        return (
            self._intro_progress < 1.0
            or self._reticle_progress < 1.0
            or self._click_pulse_progress < 1.0
        )

    def is_reticle_snapping(self) -> bool:
        """Returns True while the 4-corner bracket reticle is snapping between buttons."""
        return self._reticle_progress < 1.0

    def hover_progress(self, key: MenuAction) -> float:
        """Returns normalized hover blend ``0.0 -> 1.0`` for ``'start'`` or ``'exit'``."""
        return self._hover_progress.get(key, 0.0)

    def sheen_progress(self, key: MenuAction) -> float:
        """Returns normalized optical hover sheen progress ``0.0 -> 1.0`` for a button."""
        return self._sheen_progress.get(key, 1.0)

    def current_stripe_offset(self) -> int:
        """Returns horizontal diagonal stripe slide offset (``16px -> 0px``) during entry."""
        local = sub_progress(self._intro_progress, 0.0, 0.30)
        eased = ease_out_cubic(local)
        return int(round(lerp(16.0, 0.0, eased)))

    def get_reticle_state(self) -> tuple[pygame.Rect, int, float]:
        """Returns ``(current_rect, padding_px, progress)`` for the menu selection reticle."""
        target = self._button_rect_for_index(self._selected_index)
        end_pad = 0 if self._pressed_action == self.selected_action else _RETICLE_END_PADDING
        if self._reticle_from_rect is None or self._reticle_to_rect is None:
            return target.copy(), end_pad, 1.0

        eased = ease_out_expo(self._reticle_progress)
        rect = lerp_rect(self._reticle_from_rect, self._reticle_to_rect, eased)
        pad_f = lerp(float(_RETICLE_START_PADDING), float(end_pad), eased)
        padding = int(round(pad_f))
        return rect, padding, self._reticle_progress

    def mark_intro_seen(self) -> None:
        """Marks the one-time opening intro as seen and notifies the persistence hook once."""
        if self._intro_seen:
            return
        self._intro_seen = True
        if self._on_intro_seen is not None:
            self._on_intro_seen()

    def trigger_click_feedback(self, action: MenuAction) -> None:
        """Triggers the crisp 180 ms optical click/confirm pulse on ``action``."""
        self._click_pulse_action = action
        self._click_pulse_progress = 0.0

    def reset(self, *, replay_intro: bool = False) -> None:
        """Restores focus to ``START``; only replays the intro when unseen or explicitly forced."""
        self._selected_index = 0
        if replay_intro:
            self._intro_seen = False
            self._intro_progress = 0.0
        else:
            self._intro_progress = 1.0 if self._intro_seen else 0.0
        self._hover_progress = {"start": 0.0, "exit": 0.0}
        self._sheen_progress = {"start": 1.0, "exit": 1.0}
        self._prev_hovered = {"start": False, "exit": False}
        self._hover_driven = False
        self._last_mouse_pos = None
        self._pressed_action = None
        self._click_pulse_action = None
        self._click_pulse_progress = 1.0
        self._matrix_clock_s = 0.0
        self._matrix_patrol_index = 0
        self._matrix_prev_index = 0
        self._matrix_snap_progress = 1.0
        self._matrix_scan_progress = 0.0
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
        """Deterministically advances intro reveal, hover/sheen/click, reticle, and ambient fx."""
        elapsed = max(0.0, float(dt))
        self._ambient_clock_s += elapsed

        # 1. Sequential boot-reveal choreography (2.4 s, plays strictly once)
        if self._intro_progress < 1.0:
            self._intro_progress = min(
                1.0,
                self._intro_progress + (elapsed / MENU_INTRO_DURATION_S),
            )
            if self._intro_progress >= 1.0:
                self.mark_intro_seen()

        # 2. Selection reticle lock-on snap (120 ms)
        if self._reticle_progress < 1.0:
            self._reticle_progress = min(
                1.0,
                self._reticle_progress + (elapsed / RETICLE_SNAP_DURATION_S),
            )

        # 3. Tactile click/confirm optical pulse (140 ms)
        if self._click_pulse_progress < 1.0:
            self._click_pulse_progress = min(
                1.0,
                self._click_pulse_progress + (elapsed / BUTTON_PRESS_PULSE_DURATION_S),
            )
            if self._click_pulse_progress >= 1.0:
                self._click_pulse_action = None

        # 4. Quantized 120 ms pixel-matrix heartbeat clock
        self._loader_clock_s += elapsed
        if AUTO_SOLVE_TICK_S > 0.0 and self._loader_clock_s >= AUTO_SOLVE_TICK_S:
            ticks = int(self._loader_clock_s // AUTO_SOLVE_TICK_S)
            self._loader_clock_s -= ticks * AUTO_SOLVE_TICK_S
            self._loader_phase = (self._loader_phase + ticks) % 64

        # 5. Calm ambient 3x3 minimalist matrix deduction patrol (1.8 s cadence)
        if self._intro_progress >= 1.0:
            self._matrix_clock_s += elapsed
            if MENU_MATRIX_CYCLE_S > 0.0 and self._matrix_clock_s >= MENU_MATRIX_CYCLE_S:
                steps = int(self._matrix_clock_s // MENU_MATRIX_CYCLE_S)
                self._matrix_clock_s -= steps * MENU_MATRIX_CYCLE_S
                self._matrix_prev_index = self._matrix_patrol_index
                self._matrix_patrol_index = (
                    self._matrix_patrol_index + steps
                ) % len(_MATRIX_PATROL_CELLS)
                self._matrix_snap_progress = 0.0
                self._matrix_scan_progress = 0.0

            if self._matrix_snap_progress < 1.0:
                self._matrix_snap_progress = min(
                    1.0,
                    self._matrix_snap_progress + (elapsed / _MATRIX_SNAP_DURATION_S),
                )
            if self._matrix_scan_progress < 1.0:
                self._matrix_scan_progress = min(
                    1.0,
                    self._matrix_scan_progress + (elapsed / CLUE_SCAN_DURATION_S),
                )

        # 6. Crisp 70 ms hover transitions, 180 ms optical sheen & mouse-movement focus sync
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
            sheen_step = elapsed / BUTTON_SHEEN_DURATION_S if BUTTON_SHEEN_DURATION_S > 0 else 1.0
            hovered_map: dict[MenuAction, bool] = {
                "start": hovered_start,
                "exit": hovered_exit,
            }
            for key, is_hovered in hovered_map.items():
                if is_hovered and not self._prev_hovered[key]:
                    self._sheen_progress[key] = 0.0
                self._prev_hovered[key] = is_hovered

                self._hover_progress[key] = step_towards(
                    self._hover_progress[key],
                    1.0 if is_hovered else 0.0,
                    hover_step,
                )
                if self._sheen_progress[key] < 1.0:
                    self._sheen_progress[key] = min(1.0, self._sheen_progress[key] + sheen_step)

    def finish_animations(self) -> None:
        """Immediately completes all active start menu animations into a settled state."""
        self._intro_progress = 1.0
        target = self._button_rect_for_index(self._selected_index)
        self._reticle_from_rect = target.copy()
        self._reticle_to_rect = target.copy()
        self._reticle_progress = 1.0
        self._hover_progress = {"start": 0.0, "exit": 0.0}
        self._sheen_progress = {"start": 1.0, "exit": 1.0}
        self._prev_hovered = {"start": False, "exit": False}
        self._hover_driven = False
        self._pressed_action = None
        self._click_pulse_action = None
        self._click_pulse_progress = 1.0
        self._matrix_snap_progress = 1.0
        self._matrix_scan_progress = 1.0

    def handle_mouse_down(self, pos: tuple[int, int]) -> MenuAction | None:
        """Engages tactile press recoil when left mouse button goes down on a button."""
        action = self._action_at(pos)
        self._pressed_action = action
        if action == "start":
            self.select_index(0)
        elif action == "exit":
            self.select_index(1)
        return action

    def handle_mouse_up(self, pos: tuple[int, int]) -> MenuAction | None:
        """Activates the pressed button on pointer release (or cancels if dragged off)."""
        pressed = self._pressed_action
        self._pressed_action = None
        released = self._action_at(pos)
        if released is not None and (pressed is None or released == pressed):
            self.select_index(0 if released == "start" else 1)
            self.trigger_click_feedback(released)
            return released
        return None

    def handle_click(self, pos: tuple[int, int]) -> MenuAction | None:
        """Processes immediate left-mouse clicks on the Start and Exit buttons."""
        self._pressed_action = None
        if self.btn_start_rect.collidepoint(pos):
            self.select_index(0)
            self.trigger_click_feedback("start")
            return "start"
        if self.btn_exit_rect.collidepoint(pos):
            self.select_index(1)
            self.trigger_click_feedback("exit")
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
            action = self.selected_action
            self.trigger_click_feedback(action)
            return action
        if key == pygame.K_ESCAPE:
            self.select_index(1)
            self.trigger_click_feedback("exit")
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

        # 1. Right architectural diagonal-stripe wing & minimalist focal card
        self._render_right_wing(
            surface,
            puzzle_count=puzzle_count,
            active_grid_size=active_grid_size,
        )

        # 2. Left editorial wordmark stage, Start / Exit buttons, and bottom-left tagline
        self._render_left_stage(surface, mouse_pos=mouse_pos)

        # 3. Top obsidian status header & bottom 32px shortcut bar (drawn crisp above chrome)
        self._render_top_bar(surface)
        self._render_bottom_bar(surface)

    def _render_top_bar(self, surface: pygame.Surface) -> None:
        """Draws the 48px matte obsidian top terminal status strip with calm entry settle."""
        t_bar = ease_out_cubic(sub_progress(self._intro_progress, 0.0, 0.14))
        slide_y = int(round(lerp(-8.0, 0.0, t_bar)))
        alpha = int(round(lerp(0.0, 255.0, t_bar)))

        bar = self.top_bar_rect.move(0, slide_y)
        pygame.draw.rect(surface, COLOR_HEADER_BG, bar)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (bar.left, bar.bottom - 1),
            (bar.right, bar.bottom - 1),
            width=1,
        )

        if alpha <= 0:
            return

        cy = bar.centery
        # Left Acid Lime live status pip with subtle breathing pulse
        pip_alpha = breathing_alpha(
            self._ambient_clock_s,
            period_s=CLUE_BREATHE_PERIOD_S,
            min_alpha=155,
            max_alpha=255,
        )
        pip_color = lerp_color(COLOR_HEADER_BG, COLOR_ACCENT_LIME, (pip_alpha / 255.0) * t_bar)
        pygame.draw.rect(surface, pip_color, pygame.Rect(bar.left + 28, cy - 3, 6, 6))

        font_mono_bold = load_font("mono_bold", 11)
        font_mono = load_font("mono", 11)

        id_surf = font_mono_bold.render("GRIDUCTIVE // TERMINAL", True, COLOR_TEXT_PRIMARY)
        id_rect = id_surf.get_rect(midleft=(bar.left + 42, cy))
        _blit_alpha(surface, id_surf, id_rect, alpha)

        sep_x = id_rect.right + 16
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (sep_x, bar.top + 14),
            (sep_x, bar.bottom - 14),
            width=1,
        )

        mode_surf = font_mono.render("BOOT SEQUENCE", True, COLOR_TEXT_MUTED)
        _blit_alpha(surface, mode_surf, mode_surf.get_rect(midleft=(sep_x + 16, cy)), alpha)

        # Right status readout + animated 7x7 Acid Lime pixel-matrix emblem
        ready_surf = font_mono_bold.render("SYSTEM READY", True, COLOR_TEXT_PRIMARY)
        ready_rect = ready_surf.get_rect(midright=(bar.right - 28, cy))
        _blit_alpha(surface, ready_surf, ready_rect, alpha)

        if t_bar > 0.25:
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
        """Draws corner crosshairs and strictly sequential Title -> Subheading -> Buttons reveal."""
        stage = self.left_stage_rect
        draw_crosshairs(surface, stage, inset=18, size=12, color=COLOR_GRID_CROSSHAIR)

        x = stage.left + _LEFT_CONTENT_X
        top = stage.top
        t = self._intro_progress

        # =====================================================================
        # STAGE 1: TITLE (0.00 -> 0.30) — Progressive left-to-right reveal
        # =====================================================================
        # 1a. Vertical Acid Lime registration bar framing the title block
        t_rail = ease_out_cubic(sub_progress(t, 0.00, 0.12))
        rail_h = int(round(166 * t_rail))
        if rail_h > 0:
            pygame.draw.rect(
                surface,
                COLOR_ACCENT_LIME,
                pygame.Rect(x - 16, top + 74, 3, rail_h),
            )

        # 1b. Voice 4 (Monospace): Eyebrow revealed smoothly left-to-right
        t_eye = ease_out_cubic(sub_progress(t, 0.03, 0.15))
        if t_eye > 0.0:
            font_eyebrow = load_font("mono_bold", 11)
            eyebrow_surf = font_eyebrow.render(EYEBROW_TEXT, True, COLOR_ACCENT_CYAN)
            _blit_reveal_ltr(surface, eyebrow_surf, (x, top + 74), t_eye, feather_px=14)

        # 1c. Voice 1 (Condensed Wordmark): Progressive left-to-right GRIDUCTIVE reveal
        t_word = ease_out_cubic(sub_progress(t, 0.06, 0.26))
        if t_word > 0.0:
            font_wordmark = load_font("wordmark", 92)
            wordmark_surf = font_wordmark.render("GRIDUCTIVE", True, COLOR_TEXT_PRIMARY)
            _blit_reveal_ltr(
                surface,
                wordmark_surf,
                (x - 3, top + 92),
                t_word,
                feather_px=26,
            )

        # 1d. Voice 1b (Tech Display): SOLVER sub-identifier strip completing Stage 1
        t_sub = ease_out_cubic(sub_progress(t, 0.21, 0.30))
        if t_sub > 0.0:
            font_display = load_font("display", 20)
            font_meta = load_font("mono", 11)
            sub_y = top + 208
            pip_c = lerp_color(COLOR_BG, COLOR_ACCENT_LIME, min(1.0, t_sub * 2.0))
            pygame.draw.rect(surface, pip_c, pygame.Rect(x, sub_y + 8, 6, 6))
            solver_surf = font_display.render("SOLVER", True, COLOR_TEXT_PRIMARY)
            engine_surf = font_meta.render(
                "// FORMAL LOGIC PROOF ENGINE",
                True,
                COLOR_TEXT_MUTED,
            )
            strip_w = solver_surf.get_width() + 12 + engine_surf.get_width()
            strip_h = max(solver_surf.get_height(), engine_surf.get_height())
            strip_surf = pygame.Surface((strip_w, strip_h), pygame.SRCALPHA)
            strip_surf.blit(solver_surf, (0, 0))
            strip_surf.blit(
                engine_surf,
                engine_surf.get_rect(midleft=(solver_surf.get_width() + 12, 11)),
            )
            _blit_reveal_ltr(surface, strip_surf, (x + 14, sub_y), t_sub, feather_px=16)

        # =====================================================================
        # STAGE 2: SUBHEADING (0.33 -> 0.56) — Starts only after Title finishes
        # =====================================================================
        # 2a. Structural 1px horizontal divider sweeping left-to-right
        t_div = ease_out_cubic(sub_progress(t, 0.33, 0.43))
        div_y = top + 256
        div_full_end = min(stage.right - 64, x + 540)
        if t_div > 0.0:
            div_cur_end = x + int(round((div_full_end - x) * t_div))
            if div_cur_end > x:
                pygame.draw.line(
                    surface,
                    COLOR_SURFACE_BORDER,
                    (x, div_y),
                    (div_cur_end, div_y),
                    width=1,
                )
            lime_end = x + int(round(42 * t_div))
            if lime_end > x:
                pygame.draw.line(
                    surface,
                    COLOR_ACCENT_LIME,
                    (x, div_y),
                    (lime_end, div_y),
                    width=2,
                )

        # 2b. Voice 2 (Editorial Serif): Subheading gliding smoothly into view
        t_heading = ease_out_cubic(sub_progress(t, 0.37, 0.49))
        if t_heading > 0.0:
            heading_dy = int(round(lerp(10.0, 0.0, t_heading)))
            font_serif = load_font("serif", 26)
            tagline_surf = font_serif.render(
                "Deduction Without Guesswork.",
                True,
                COLOR_TEXT_PRIMARY,
            )
            _blit_alpha(
                surface,
                tagline_surf,
                (x, top + 276 + heading_dy),
                int(round(255 * t_heading)),
            )

        # 2c. Supporting concise rules summary completing Stage 2
        t_desc = ease_out_cubic(sub_progress(t, 0.45, 0.56))
        if t_desc > 0.0:
            desc_dy = int(round(lerp(8.0, 0.0, t_desc)))
            desc_alpha = int(round(255 * t_desc))
            font_desc = load_font("mono", 12)
            desc_lines = (
                "Every verdict must be logically forced by revealed clues.",
                "Speculative guesses and contradictions are strictly rejected.",
            )
            desc_y = top + 320 + desc_dy
            for line in desc_lines:
                _blit_alpha(
                    surface,
                    font_desc.render(line, True, COLOR_TEXT_SECONDARY),
                    (x, desc_y),
                    desc_alpha,
                )
                desc_y += 20

        # =====================================================================
        # STAGE 3: BUTTONS (0.59 -> 0.83) — Top-to-bottom after Subheading
        # =====================================================================
        t_cmd = ease_out_cubic(sub_progress(t, 0.59, 0.65))
        if t_cmd > 0.0:
            cmd_dy = int(round(lerp(-8.0, 0.0, t_cmd)))
            font_cmd = load_font("mono_bold", 10)
            _blit_alpha(
                surface,
                font_cmd.render("COMMAND // SELECT OPERATION", True, COLOR_TEXT_MUTED),
                (self.btn_start_rect.left, self.btn_start_rect.top - 22 + cmd_dy),
                int(round(255 * t_cmd)),
            )

        # 3a. START button enters smoothly from top to bottom (0.61 -> 0.72)
        t_btn1 = ease_out_cubic(self.start_button_reveal_progress)
        btn1_dy = int(round(lerp(-18.0, 0.0, t_btn1)))
        if t_btn1 > 0.0:
            self._render_menu_button(
                surface,
                rect=self.btn_start_rect.move(0, btn1_dy),
                action="start",
                index_tag="01",
                label="START",
                subtitle="LAUNCH DEDUCTION SESSION",
                key_label="Enter",
                is_focused=(self._selected_index == 0),
                mouse_pos=mouse_pos,
                intro_t=t_btn1,
            )

        # 3b. EXIT button enters smoothly from top to bottom after START finishes (0.72 -> 0.83)
        t_btn2 = ease_out_cubic(self.exit_button_reveal_progress)
        btn2_dy = int(round(lerp(-18.0, 0.0, t_btn2)))
        if t_btn2 > 0.0:
            self._render_menu_button(
                surface,
                rect=self.btn_exit_rect.move(0, btn2_dy),
                action="exit",
                index_tag="02",
                label="EXIT",
                subtitle="TERMINATE APPLICATION",
                key_label="Esc",
                is_focused=(self._selected_index == 1),
                mouse_pos=mouse_pos,
                intro_t=t_btn2,
            )

        # 3c. Selection reticle locks gently onto the focused button once buttons settle
        t_ret = ease_out_cubic(sub_progress(t, 0.81, 0.89))
        if t_ret > 0.0:
            reticle_rect, reticle_pad, _ = self.get_reticle_state()
            intro_extra_pad = int(round(lerp(6.0, 0.0, t_ret)))
            active_btn_dy = btn1_dy if self._selected_index == 0 else btn2_dy
            draw_reticle(
                surface,
                reticle_rect.move(0, active_btn_dy),
                arm=10,
                thickness=2,
                padding=reticle_pad + intro_extra_pad,
            )

        # =====================================================================
        # STAGE 4: SUPPORTING PERIPHERY (0.84 -> 1.00) — Bottom-left tagline
        # =====================================================================
        self._render_bottom_tagline(surface, t)

    def _render_bottom_tagline(self, surface: pygame.Surface, intro_t: float) -> None:
        """Draws the grid-aligned philosophical tagline at the bottom-left of the stage."""
        t_tag = ease_out_cubic(sub_progress(intro_t, 0.88, 0.99))
        if t_tag <= 0.0:
            return

        rect = self.tagline_rect
        dy = int(round(lerp(6.0, 0.0, t_tag)))
        alpha = int(round(255 * t_tag))

        # Subtle vertical registration tick echoing the top Acid Lime rail at x - 16
        tick_h = int(round(12 * t_tag))
        if tick_h > 0:
            tick_color = lerp_color(COLOR_BG, COLOR_BORDER_STRONG, t_tag)
            pygame.draw.rect(
                surface,
                tick_color,
                pygame.Rect(rect.left - 16, rect.centery + dy - tick_h // 2, 2, tick_h),
            )

        font_tagline = load_font("mono", 11)
        tagline_color = lerp_color(COLOR_TEXT_MUTED, COLOR_TEXT_SECONDARY, 0.45)
        tag_surf = font_tagline.render(BOTTOM_TAGLINE_TEXT, True, tagline_color)
        tag_pos = tag_surf.get_rect(midleft=(rect.left, rect.centery + dy))
        _blit_alpha(surface, tag_surf, tag_pos, alpha)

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
        intro_t: float = 1.0,
    ) -> None:
        """Draws a crisp Graphic Realism command button with hover, sheen, recoil & click pulse."""
        if self._hover_driven:
            hover_t = ease_out_cubic(self._hover_progress[action])
        else:
            hover_t = 1.0 if rect.collidepoint(mouse_pos) else 0.0

        active_t = max(hover_t, 1.0 if is_focused else 0.0)
        is_pressed = self._pressed_action == action
        draw_rect = rect.inflate(-2, -2) if is_pressed else rect

        # Optical click/confirm flash boost on immediate activation
        is_pulsing = self._click_pulse_action == action and self._click_pulse_progress < 1.0
        flash_boost = (1.0 - ease_out_cubic(self._click_pulse_progress)) if is_pulsing else 0.0

        if action == "start":
            # Hero CTA: Stark White unfocused -> Acid Lime focused -> bright Acid Lime hovered
            if is_focused:
                bg = lerp_color(COLOR_ACCENT_LIME, COLOR_ACCENT_LIME_HOVER, hover_t)
                rail_color = COLOR_ACCENT_LIME_HOVER
            else:
                bg = lerp_color(COLOR_INVERT_BG, COLOR_ACCENT_LIME, hover_t)
                rail_color = COLOR_ACCENT_LIME
            if flash_boost > 0.0:
                bg = lerp_color(bg, COLOR_INVERT_BG, flash_boost * 0.55)
            border = bg
            text_color = COLOR_INK_DARK
            sub_color = (42, 46, 54)
            idx_color = COLOR_INK_DARK
            sep_color = (40, 44, 52)
            key_bg = COLOR_INK_DARK
            key_fg = bg
            pulse_color: ColorRGB = COLOR_ACCENT_LIME
            sheen_color: tuple[int, int, int, int] = (255, 255, 255, 85)
        else:
            # Tactical Exit: Matte elevated slate -> tinted Signal Crimson on focus/hover
            bg = lerp_color(COLOR_SURFACE_ELEVATED, COLOR_STATUS_CRIMINAL_BG, active_t)
            border = lerp_color(COLOR_BORDER_STRONG, COLOR_STATUS_CRIMINAL, active_t)
            rail_color = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t)
            if flash_boost > 0.0:
                bg = lerp_color(bg, COLOR_STATUS_CRIMINAL, flash_boost * 0.35)
                border = lerp_color(border, COLOR_INVERT_BG, flash_boost * 0.5)
            text_color = COLOR_TEXT_PRIMARY
            sub_color = lerp_color(COLOR_TEXT_MUTED, COLOR_TEXT_SECONDARY, active_t)
            idx_color = lerp_color(COLOR_TEXT_MUTED, COLOR_STATUS_CRIMINAL, active_t)
            sep_color = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t * 0.6)
            key_bg = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, active_t)
            key_fg = COLOR_TEXT_PRIMARY
            pulse_color = COLOR_STATUS_CRIMINAL
            sheen_color = (255, 96, 118, 65)

        # Render into temporary alpha surface only during intro fade; direct blit when settled
        if intro_t < 1.0:
            local_surf = pygame.Surface(draw_rect.size, pygame.SRCALPHA)
            local_rect = pygame.Rect(0, 0, draw_rect.width, draw_rect.height)
            self._paint_button_contents(
                local_surf,
                rect=local_rect,
                action=action,
                index_tag=index_tag,
                label=label,
                subtitle=subtitle,
                key_label=key_label,
                bg=bg,
                border=border,
                rail_color=rail_color,
                text_color=text_color,
                sub_color=sub_color,
                idx_color=idx_color,
                sep_color=sep_color,
                key_bg=key_bg,
                key_fg=key_fg,
                hover_t=hover_t,
                sheen_color=sheen_color,
            )
            local_surf.set_alpha(int(round(255 * intro_t)))
            surface.blit(local_surf, draw_rect.topleft)
        else:
            self._paint_button_contents(
                surface,
                rect=draw_rect,
                action=action,
                index_tag=index_tag,
                label=label,
                subtitle=subtitle,
                key_label=key_label,
                bg=bg,
                border=border,
                rail_color=rail_color,
                text_color=text_color,
                sub_color=sub_color,
                idx_color=idx_color,
                sep_color=sep_color,
                key_bg=key_bg,
                key_fg=key_fg,
                hover_t=hover_t,
                sheen_color=sheen_color,
            )

        # Expanding 1px optical confirm pulse ring on click/Enter activation
        if is_pulsing:
            p_eased = ease_out_cubic(self._click_pulse_progress)
            expand = int(round(lerp(0.0, 8.0, p_eased)))
            ring_alpha = int(round(lerp(240.0, 0.0, p_eased)))
            if ring_alpha > 0:
                ring_rect = rect.inflate(expand * 2, expand * 2)
                ring_surf = pygame.Surface(ring_rect.size, pygame.SRCALPHA)
                pygame.draw.rect(
                    ring_surf,
                    (*pulse_color, ring_alpha),
                    pygame.Rect(0, 0, ring_rect.width, ring_rect.height),
                    width=1,
                    border_radius=CONTROL_CORNER_RADIUS,
                )
                surface.blit(ring_surf, ring_rect.topleft)

    def _paint_button_contents(
        self,
        surface: pygame.Surface,
        *,
        rect: pygame.Rect,
        action: MenuAction,
        index_tag: str,
        label: str,
        subtitle: str,
        key_label: str,
        bg: ColorRGB,
        border: ColorRGB,
        rail_color: ColorRGB,
        text_color: ColorRGB,
        sub_color: ColorRGB,
        idx_color: ColorRGB,
        sep_color: ColorRGB,
        key_bg: ColorRGB,
        key_fg: ColorRGB,
        hover_t: float,
        sheen_color: tuple[int, int, int, int],
    ) -> None:
        """Paints the interior geometry, optical hover sheen, and labels of a command button."""
        pygame.draw.rect(surface, bg, rect, border_radius=CONTROL_CORNER_RADIUS)
        pygame.draw.rect(surface, border, rect, width=1, border_radius=CONTROL_CORNER_RADIUS)

        # Left tactical rail expands subtly 4px -> 6px on hover
        rail_w = int(round(lerp(4.0, 6.0, hover_t)))
        pygame.draw.rect(
            surface,
            rail_color,
            pygame.Rect(rect.left, rect.top, rail_w, rect.height),
            border_top_left_radius=CONTROL_CORNER_RADIUS,
            border_bottom_left_radius=CONTROL_CORNER_RADIUS,
        )

        # Razor-sharp diagonal optical sheen sweeping across the button on hover entry
        sheen_p = self._sheen_progress.get(action, 1.0)
        if 0.0 < sheen_p < 1.0:
            sheen_eased = ease_out_cubic(sheen_p)
            band_x = int(round(lerp(-36.0, float(rect.width + 36), sheen_eased)))
            sheen_surf = pygame.Surface(rect.size, pygame.SRCALPHA)
            pts = (
                (band_x - 14, rect.height),
                (band_x + 4, rect.height),
                (band_x + 20, 0),
                (band_x + 2, 0),
            )
            pygame.draw.polygon(sheen_surf, sheen_color, pts)
            surface.blit(sheen_surf, rect.topleft)

        # Subtle +4px rightward micro-nudge on hover for crisp mechanical tactility
        nudge_x = int(round(lerp(0.0, 4.0, hover_t)))

        # Index number column ("01" / "02")
        font_idx = load_font("mono_bold", 12)
        idx_surf = font_idx.render(index_tag, True, idx_color)
        idx_rect = idx_surf.get_rect(center=(rect.left + 28 + nudge_x // 2, rect.centery))
        surface.blit(idx_surf, idx_rect)

        sep_x = rect.left + 50 + nudge_x // 2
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

        text_x = sep_x + 16 + nudge_x // 2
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
        """Draws the calm striped right wing and minimalist Obsidian logic-matrix focal card."""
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

        # Stage 4: Minimalist right-wing focal card settles calmly after Buttons complete
        t_card = ease_out_cubic(sub_progress(self._intro_progress, 0.84, 0.96))
        if t_card <= 0.0:
            return

        card_dy = int(round(lerp(10.0, 0.0, t_card)))
        card = self.dossier_card_rect.move(0, card_dy)
        card_alpha = int(round(255 * t_card))

        # Floating Obsidian focal container with generous internal whitespace
        if card_alpha >= 255:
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
        else:
            card_surf = pygame.Surface(card.size, pygame.SRCALPHA)
            local = pygame.Rect(0, 0, card.width, card.height)
            pygame.draw.rect(
                card_surf,
                (*COLOR_SURFACE_INSPECTOR, card_alpha),
                local,
                border_radius=CARD_CORNER_RADIUS,
            )
            pygame.draw.rect(
                card_surf,
                (*COLOR_SURFACE_BORDER, card_alpha),
                local,
                width=1,
                border_radius=CARD_CORNER_RADIUS,
            )
            surface.blit(card_surf, card.topleft)

        draw_crosshairs(surface, card, inset=10, size=6, color=COLOR_GRID_CROSSHAIR)

        # Minimal quiet header (aligned flush to the 28px Swiss-grid inner column)
        pad_x = 28
        font_eyebrow = load_font("mono_bold", 10)
        header_cy = card.top + 28
        pip_alpha = breathing_alpha(
            self._ambient_clock_s,
            period_s=CLUE_BREATHE_PERIOD_S,
            min_alpha=155,
            max_alpha=255,
        )
        pip_color = lerp_color(
            COLOR_SURFACE_INSPECTOR,
            COLOR_ACCENT_LIME,
            (pip_alpha / 255.0) * t_card,
        )
        pygame.draw.rect(surface, pip_color, pygame.Rect(card.left + pad_x, header_cy - 2, 4, 4))

        hdr_surf = font_eyebrow.render("LOGIC MATRIX", True, COLOR_TEXT_SECONDARY)
        _blit_alpha(
            surface,
            hdr_surf,
            hdr_surf.get_rect(midleft=(card.left + pad_x + 12, header_cy)),
            card_alpha,
        )

        grid_tag = f"{active_grid_size}x{active_grid_size}" if active_grid_size else "3x3"
        tag_surf = font_eyebrow.render(grid_tag, True, COLOR_TEXT_MUTED)
        _blit_alpha(
            surface,
            tag_surf,
            tag_surf.get_rect(midright=(card.right - pad_x, header_cy)),
            card_alpha,
        )

        # Minimalist 3x3 architectural schematic (purely decorative — strict Boundary 4)
        self._render_blueprint_schematic(surface, dy=card_dy)

        # Airy minimalist 2-column Swiss typographic telemetry footer
        t_foot = ease_out_cubic(sub_progress(self._intro_progress, 0.90, 1.00))
        if t_foot <= 0.0:
            return
        foot_alpha = int(round(255 * t_foot))

        div_y = self.schematic_rect.bottom + card_dy + 26
        div_w = int(round((card.width - pad_x * 2) * t_foot))
        if div_w > 0:
            pygame.draw.line(
                surface,
                COLOR_SURFACE_BORDER,
                (card.left + pad_x, div_y),
                (card.left + pad_x + div_w, div_y),
                width=1,
            )

        stats_top = div_y + 20
        font_meta = load_font("mono", 9)
        font_val = load_font("mono_bold", 13)

        archive_val = f"{puzzle_count:02d} SECTORS" if puzzle_count > 0 else "READY"
        board_val = f"{active_grid_size}x{active_grid_size} GRID" if active_grid_size else "STANDBY"

        # Column 1: ARCHIVE
        _blit_alpha(
            surface,
            font_meta.render("ARCHIVE", True, COLOR_TEXT_MUTED),
            (card.left + pad_x, stats_top),
            foot_alpha,
        )
        _blit_alpha(
            surface,
            font_val.render(archive_val, True, COLOR_TEXT_PRIMARY),
            (card.left + pad_x, stats_top + 15),
            foot_alpha,
        )

        # Subtle vertical hairline divider between the two metrics
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (card.centerx, stats_top + 2),
            (card.centerx, stats_top + 30),
            width=1,
        )

        # Column 2: BOARD
        col2_x = card.centerx + 18
        _blit_alpha(
            surface,
            font_meta.render("BOARD", True, COLOR_TEXT_MUTED),
            (col2_x, stats_top),
            foot_alpha,
        )
        _blit_alpha(
            surface,
            font_val.render(board_val, True, COLOR_TEXT_PRIMARY),
            (col2_x, stats_top + 15),
            foot_alpha,
        )

        # Quiet bottom status line
        foot_y = card.bottom - 22
        pygame.draw.rect(
            surface,
            lerp_color(COLOR_SURFACE_INSPECTOR, COLOR_ACCENT_CYAN, t_foot * 0.8),
            pygame.Rect(card.left + pad_x, foot_y - 2, 4, 4),
        )
        status_surf = font_meta.render("STANDBY", True, COLOR_TEXT_MUTED)
        _blit_alpha(
            surface,
            status_surf,
            status_surf.get_rect(midleft=(card.left + pad_x + 10, foot_y)),
            foot_alpha,
        )
        core_surf = font_eyebrow.render("DPLL-SAT", True, COLOR_TEXT_MUTED)
        _blit_alpha(
            surface,
            core_surf,
            core_surf.get_rect(midright=(card.right - pad_x, foot_y)),
            foot_alpha,
        )

    def _matrix_cell_rect(self, row: int, col: int, dy: int = 0) -> pygame.Rect:
        """Computes the crisp minimalist square rect for schematic cell ``(row, col)``."""
        box = self.schematic_rect.move(0, dy)
        gap = 13
        cell_side = (box.width - gap * 2) // 3
        total_span = cell_side * 3 + gap * 2
        origin_x = box.left + (box.width - total_span) // 2
        origin_y = box.top + (box.height - total_span) // 2
        return pygame.Rect(
            origin_x + col * (cell_side + gap),
            origin_y + row * (cell_side + gap),
            cell_side,
            cell_side,
        )

    def _render_blueprint_schematic(self, surface: pygame.Surface, *, dy: int = 0) -> None:
        """Draws a minimalist, high-whitespace 3×3 architectural logic matrix with calm motion."""
        active_rc = _MATRIX_PATROL_CELLS[self._matrix_patrol_index]
        prev_rc = _MATRIX_PATROL_CELLS[self._matrix_prev_index]
        t_intro = self._intro_progress

        for r_idx in range(3):
            for c_idx in range(3):
                # Subtle diagonal cascade inside Stage 4 after focal card appears
                diag_start = 0.85 + (r_idx + c_idx) * 0.015
                t_cell = ease_out_cubic(sub_progress(t_intro, diag_start, diag_start + 0.08))
                if t_cell <= 0.0:
                    continue

                cell_dy = int(round(lerp(4.0, 0.0, t_cell)))
                cell_rect = self._matrix_cell_rect(r_idx, c_idx, dy=dy + cell_dy)
                rc = (r_idx, c_idx)

                is_innocent = rc in _MATRIX_INNOCENT_CELLS
                is_criminal = rc in _MATRIX_CRIMINAL_CELLS
                is_active = rc == active_rc

                if is_innocent:
                    fill = lerp_color(COLOR_CARD_BACK, COLOR_STATUS_INNOCENT_BG, 0.55)
                    border = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_INNOCENT, 0.45)
                elif is_criminal:
                    fill = lerp_color(COLOR_CARD_BACK, COLOR_STATUS_CRIMINAL_BG, 0.55)
                    border = lerp_color(COLOR_SURFACE_BORDER, COLOR_STATUS_CRIMINAL, 0.45)
                else:
                    fill = COLOR_CARD_BACK
                    border = COLOR_SURFACE_BORDER

                if t_cell < 1.0:
                    fill = lerp_color(COLOR_SURFACE_INSPECTOR, fill, t_cell)
                    border = lerp_color(COLOR_SURFACE_INSPECTOR, border, t_cell)

                pygame.draw.rect(surface, fill, cell_rect, border_radius=CARD_CORNER_RADIUS)
                pygame.draw.rect(
                    surface,
                    border,
                    cell_rect,
                    width=1,
                    border_radius=CARD_CORNER_RADIUS,
                )

                cx, cy = cell_rect.center
                if is_innocent:
                    # Delicate 2px top semantic edge bar + minimalist procedural checkmark
                    bar_c = lerp_color(COLOR_SURFACE_INSPECTOR, COLOR_STATUS_INNOCENT, t_cell)
                    pygame.draw.rect(
                        surface,
                        bar_c,
                        pygame.Rect(cell_rect.left + 1, cell_rect.top + 1, cell_rect.width - 2, 2),
                    )
                    if t_cell > 0.5:
                        pygame.draw.lines(
                            surface,
                            bar_c,
                            False,
                            ((cx - 5, cy), (cx - 1, cy + 4), (cx + 6, cy - 4)),
                            width=2,
                        )
                elif is_criminal:
                    # Delicate 2px top semantic edge bar + minimalist procedural cross
                    bar_c = lerp_color(COLOR_SURFACE_INSPECTOR, COLOR_STATUS_CRIMINAL, t_cell)
                    pygame.draw.rect(
                        surface,
                        bar_c,
                        pygame.Rect(cell_rect.left + 1, cell_rect.top + 1, cell_rect.width - 2, 2),
                    )
                    if t_cell > 0.5:
                        pygame.draw.line(surface, bar_c, (cx - 4, cy - 4), (cx + 4, cy + 4), 2)
                        pygame.draw.line(surface, bar_c, (cx + 4, cy - 4), (cx - 4, cy + 4), 2)
                else:
                    # Minimal quiet centered registration dot (generous negative space)
                    dot_c = lerp_color(COLOR_SURFACE_INSPECTOR, COLOR_GRID_CROSSHAIR, t_cell)
                    pygame.draw.rect(surface, dot_c, pygame.Rect(cx - 1, cy - 1, 2, 2))

                # Subtle Electric Cyan optical scanline sweep on the active deduction patrol cell
                if is_active and t_intro >= 0.96:
                    if self._matrix_scan_progress < 1.0:
                        scan_p = ease_out_cubic(self._matrix_scan_progress)
                        wash_h = max(1, int(round(cell_rect.height * scan_p)))
                        wash_alpha = int(round(lerp(36.0, 12.0, scan_p)))
                        wash = pygame.Surface((cell_rect.width - 2, wash_h), pygame.SRCALPHA)
                        wash.fill((*COLOR_ACCENT_CYAN, wash_alpha))
                        surface.blit(wash, (cell_rect.left + 1, cell_rect.top + 1))

                        line_y = cell_rect.top + wash_h - 1
                        pygame.draw.line(
                            surface,
                            COLOR_ACCENT_CYAN,
                            (cell_rect.left + 1, line_y),
                            (cell_rect.right - 2, line_y),
                            width=1,
                        )

                    # Crisp 3x3 Acid Lime lock-on pip in top-right corner of the active tile
                    pygame.draw.rect(
                        surface,
                        COLOR_ACCENT_LIME,
                        pygame.Rect(cell_rect.right - 7, cell_rect.top + 4, 3, 3),
                    )

        # Minimalist 4-corner white reticle smoothly gliding across the active patrol cell
        t_ret = ease_out_cubic(sub_progress(t_intro, 0.92, 1.00))
        if t_ret > 0.0:
            prev_rect = self._matrix_cell_rect(prev_rc[0], prev_rc[1], dy=dy)
            curr_rect = self._matrix_cell_rect(active_rc[0], active_rc[1], dy=dy)
            snap_eased = ease_out_expo(self._matrix_snap_progress)
            ret_rect = lerp_rect(prev_rect, curr_rect, snap_eased)
            pad = int(round(lerp(5.0, 2.0, min(t_ret, snap_eased))))
            draw_reticle(surface, ret_rect, arm=6, thickness=1, padding=pad)

    def _render_bottom_bar(self, surface: pygame.Surface) -> None:
        """Draws the 32px bottom utility bar matching the in-game HUD footer."""
        t_bar = ease_out_cubic(sub_progress(self._intro_progress, 0.90, 1.00))
        slide_y = int(round(lerp(6.0, 0.0, t_bar)))
        alpha = int(round(lerp(0.0, 255.0, t_bar)))

        bar = self.bottom_bar_rect.move(0, slide_y)
        pygame.draw.rect(surface, COLOR_FOOTER_BG, bar)
        pygame.draw.line(
            surface,
            COLOR_SURFACE_BORDER,
            (bar.left, bar.top),
            (bar.right, bar.top),
            width=1,
        )

        if alpha <= 0:
            return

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
                bg_color=lerp_color(COLOR_FOOTER_BG, COLOR_INVERT_BG, t_bar),
                text_color=COLOR_INK_DARK,
                height=16,
                min_width=16,
                padding_x=4,
                font_size=10,
            )
            lbl_surf = font_lbl.render(desc, True, COLOR_TEXT_SECONDARY)
            lbl_rect = lbl_surf.get_rect(midleft=(cap_rect.right + 5, cy))
            _blit_alpha(surface, lbl_surf, lbl_rect, alpha)
            x = lbl_rect.right + 14

        font_tag = load_font("mono_bold", 11)
        tag_surf = font_tag.render("DPLL // BOUNDARY-4", True, COLOR_TEXT_MUTED)
        tag_rect = tag_surf.get_rect(midright=(bar.right - 28, cy))
        _blit_alpha(surface, tag_surf, tag_rect, alpha)

        pip_rect = pygame.Rect(tag_rect.left - 10, cy - 2, 4, 4)
        pygame.draw.rect(
            surface,
            lerp_color(COLOR_FOOTER_BG, COLOR_ACCENT_CYAN, t_bar),
            pip_rect,
        )
