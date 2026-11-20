"""Unified 3-phase full-screen scene transition engine (60 FPS deterministic).

Implements a single consistent full-screen Slide-In -> Hold -> Slide-Out transition
applied across all screen flows (Menu <-> Puzzle Selector <-> Gameplay, Pause -> Selector/Menu):

1. **Enter (Slide In):** A full-screen Graphic Realism obsidian panel slides into view until
   it completely covers the viewport (``offset_x: -W -> 0`` or ``+W -> 0``).
2. **Hold (Background Load):** The panel stays locked covering 100% of the viewport while the
   target scene loads/initializes (executing ``on_load`` once fully covered and optionally
   waiting on ``is_ready``).
3. **Exit (Slide Out):** Once loading completes, the same full-screen panel continues sliding
   out in the same direction (``0 -> +W`` or ``0 -> -W``) to reveal the newly initialized scene.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pygame

from griductive.gui.fx import (
    AUTO_SOLVE_TICK_S,
    TRANSITION_ENTER_DURATION_S,
    TRANSITION_EXIT_DURATION_S,
    TRANSITION_HOLD_DURATION_S,
    clamp01,
    ease_in_out_cubic,
    ease_out_cubic,
    lerp,
)
from griductive.gui.primitives import draw_crosshairs, draw_pixel_loader
from griductive.gui.theme import (
    BOTTOM_BAR_HEIGHT,
    CARD_CORNER_RADIUS,
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_GRID_CROSSHAIR,
    COLOR_SURFACE_BORDER,
    COLOR_SURFACE_INSPECTOR,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    ColorRGB,
    load_font,
)

TransitionPhase = Literal["idle", "enter", "hold", "exit"]
TransitionDirection = Literal["left_to_right", "right_to_left"]
TransitionStyle = Literal["slide_curtain", "none"]

_TOP_HAIRLINE_Y = 48
_EDGE_ACCENT_WIDTH = 3
_EPS = 1e-9


@dataclass(frozen=True)
class TransitionConfig:
    """Tunable parameters for the unified 3-phase full-screen slide transition.

    Edit ``DEFAULT_TRANSITION_CONFIG`` (or pass a custom config to ``SceneTransition.start``)
    to tune timing, direction, or accent color without modifying scene or app code.
    """

    style: TransitionStyle = "slide_curtain"
    enter_duration_s: float = TRANSITION_ENTER_DURATION_S
    hold_duration_s: float = TRANSITION_HOLD_DURATION_S
    exit_duration_s: float = TRANSITION_EXIT_DURATION_S
    direction: TransitionDirection = "left_to_right"
    accent_color: ColorRGB = COLOR_ACCENT_LIME
    title: str = "GRIDUCTIVE // TRANSFER"
    subtitle: str = "SYNCHRONIZING VIEWPORT"

    @property
    def duration_s(self) -> float:
        """Total transition duration across enter + hold + exit phases in seconds."""
        if self.style == "none":
            return 0.0
        return (
            max(0.0, self.enter_duration_s)
            + max(0.0, self.hold_duration_s)
            + max(0.0, self.exit_duration_s)
        )


# Global unified transition preset shared across Menu <-> Selector <-> Gameplay.
DEFAULT_TRANSITION_CONFIG = TransitionConfig(
    style="slide_curtain",
    enter_duration_s=TRANSITION_ENTER_DURATION_S,
    hold_duration_s=TRANSITION_HOLD_DURATION_S,
    exit_duration_s=TRANSITION_EXIT_DURATION_S,
    direction="left_to_right",
    accent_color=COLOR_ACCENT_LIME,
)


@dataclass(frozen=True)
class TransitionFrame:
    """Immutable per-frame state passed to a registered transition renderer."""

    phase: TransitionPhase
    phase_progress: float
    progress: float
    offset_x: int
    loader_phase: int


TransitionRenderer = Callable[
    [pygame.Surface, pygame.Surface | None, TransitionFrame, TransitionConfig],
    None,
]


def _render_slide_curtain(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    frame: TransitionFrame,
    config: TransitionConfig,
) -> None:
    """Renders the rigid full-screen Graphic Realism slide-in / hold / slide-out curtain.

    - ``enter``: Keeps ``from_snapshot`` frozen underneath while the full-screen panel
      slides in until ``offset_x == 0`` (100% viewport coverage).
    - ``hold``: Full-screen panel stays locked at ``(0, 0)`` covering 100% of the frame while
      scene data loads and the ``7x7`` pixel-matrix loader ticks.
    - ``exit``: The newly initialized live scene is already rendered onto ``surface``; the same
      full-screen panel continues sliding off-screen in the same direction to reveal it.
    """
    w, h = surface.get_size()
    viewport = pygame.Rect(0, 0, w, h)

    if frame.phase == "enter" and from_snapshot is not None:
        surface.blit(from_snapshot, (0, 0))

    panel_rect = pygame.Rect(frame.offset_x, 0, w, h)
    if not panel_rect.colliderect(viewport):
        return

    # 1. Rigid full-screen matte obsidian curtain body
    pygame.draw.rect(surface, COLOR_BG, panel_rect)

    # 2. Architectural header/footer alignment hairlines & corner registration crosshairs
    top_y = min(h - 1, _TOP_HAIRLINE_Y)
    bot_y = max(0, h - BOTTOM_BAR_HEIGHT)
    pygame.draw.line(
        surface,
        COLOR_SURFACE_BORDER,
        (panel_rect.left, top_y),
        (panel_rect.right - 1, top_y),
        width=1,
    )
    pygame.draw.line(
        surface,
        COLOR_SURFACE_BORDER,
        (panel_rect.left, bot_y),
        (panel_rect.right - 1, bot_y),
        width=1,
    )
    draw_crosshairs(surface, panel_rect, inset=18, size=12, color=COLOR_GRID_CROSSHAIR)

    # 3. Centered minimal Graphic Realism transfer emblem (translates rigidly with panel)
    card_w = min(320, max(220, w - 64))
    card_h = 72
    card_rect = pygame.Rect(0, 0, card_w, card_h)
    card_rect.center = panel_rect.center

    pygame.draw.rect(
        surface,
        COLOR_SURFACE_INSPECTOR,
        card_rect,
        border_radius=CARD_CORNER_RADIUS,
    )
    pygame.draw.rect(
        surface,
        COLOR_SURFACE_BORDER,
        card_rect,
        width=1,
        border_radius=CARD_CORNER_RADIUS,
    )
    pygame.draw.rect(
        surface,
        config.accent_color,
        pygame.Rect(card_rect.left, card_rect.top, 4, card_rect.height),
        border_top_left_radius=CARD_CORNER_RADIUS,
        border_bottom_left_radius=CARD_CORNER_RADIUS,
    )

    loader_cx = card_rect.left + 32
    draw_pixel_loader(
        surface,
        (loader_cx, card_rect.centery),
        phase=frame.loader_phase,
        grid_size=7,
        pixel_size=3,
        gap=1,
        active_color=config.accent_color,
        center=True,
    )

    font_title = load_font("mono_bold", 11)
    font_sub = load_font("mono", 10)
    text_x = loader_cx + 26
    title_text = config.title or "GRIDUCTIVE // TRANSFER"
    sub_text = config.subtitle or "SYNCHRONIZING VIEWPORT"
    title_surf = font_title.render(title_text, True, COLOR_TEXT_PRIMARY)
    sub_surf = font_sub.render(sub_text, True, COLOR_TEXT_SECONDARY)
    surface.blit(title_surf, (text_x, card_rect.top + 18))
    surface.blit(sub_surf, (text_x, card_rect.top + 40))

    # 4. Crisp 3px optical leading & trailing edge beams + 1px inner structural hairlines
    edge_w = _EDGE_ACCENT_WIDTH
    pygame.draw.rect(surface, config.accent_color, pygame.Rect(panel_rect.left, 0, edge_w, h))
    pygame.draw.rect(
        surface,
        config.accent_color,
        pygame.Rect(panel_rect.right - edge_w, 0, edge_w, h),
    )
    pygame.draw.line(
        surface,
        COLOR_SURFACE_BORDER,
        (panel_rect.left + edge_w, 0),
        (panel_rect.left + edge_w, h),
        width=1,
    )
    pygame.draw.line(
        surface,
        COLOR_SURFACE_BORDER,
        (panel_rect.right - edge_w - 1, 0),
        (panel_rect.right - edge_w - 1, h),
        width=1,
    )


def _render_none(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    frame: TransitionFrame,
    config: TransitionConfig,
) -> None:
    """No-op transition renderer for instant scene changes."""


# Pluggable style registry — unified full-screen slide_curtain + instant none.
TRANSITION_RENDERERS: dict[str, TransitionRenderer] = {
    "slide_curtain": _render_slide_curtain,
    "none": _render_none,
}


class SceneTransition:
    """Stateful deterministic 3-phase controller (Enter -> Hold -> Exit) for scene switches."""

    def __init__(self, default_config: TransitionConfig = DEFAULT_TRANSITION_CONFIG) -> None:
        self.default_config = default_config
        self._phase: TransitionPhase = "idle"
        self._phase_elapsed_s: float = 0.0
        self._load_executed: bool = True
        self._config: TransitionConfig = default_config
        self._from_snapshot: pygame.Surface | None = None
        self._on_load: Callable[[], None] | None = None
        self._is_ready: Callable[[], bool] | None = None
        self._loader_clock_s: float = 0.0
        self._loader_phase: int = 0

    @property
    def is_active(self) -> bool:
        """Returns True while any phase (``enter``, ``hold``, or ``exit``) is running."""
        return self._phase != "idle"

    @property
    def phase(self) -> TransitionPhase:
        """Current transition phase: ``'idle'``, ``'enter'``, ``'hold'``, or ``'exit'``."""
        return self._phase

    @property
    def phase_progress(self) -> float:
        """Normalized progress ``[0.0, 1.0]`` within the current phase."""
        if self._phase == "idle":
            return 1.0
        if self._phase == "enter":
            dur = max(0.0, self._config.enter_duration_s)
        elif self._phase == "hold":
            dur = max(0.0, self._config.hold_duration_s)
        else:
            dur = max(0.0, self._config.exit_duration_s)
        if dur <= 0.0:
            return 1.0
        return clamp01(self._phase_elapsed_s / dur)

    @property
    def progress(self) -> float:
        """Overall normalized transition progress in ``[0.0, 1.0]`` across enter+hold+exit."""
        if self._phase == "idle":
            return 1.0
        total = self._config.duration_s
        if total <= 0.0:
            return 1.0
        enter_dur = max(0.0, self._config.enter_duration_s)
        hold_dur = max(0.0, self._config.hold_duration_s)
        exit_dur = max(0.0, self._config.exit_duration_s)

        if self._phase == "enter":
            elapsed = min(enter_dur, self._phase_elapsed_s)
        elif self._phase == "hold":
            elapsed = enter_dur + min(hold_dur, self._phase_elapsed_s)
        else:
            elapsed = enter_dur + hold_dur + min(exit_dur, self._phase_elapsed_s)
        return clamp01(elapsed / total)

    @property
    def load_completed(self) -> bool:
        """Returns True once ``on_load`` has executed during the Hold phase."""
        return self._load_executed

    @property
    def midpoint_fired(self) -> bool:
        """Alias for ``load_completed`` indicating the target scene swap has executed."""
        return self._load_executed

    @property
    def has_snapshot(self) -> bool:
        """Returns True when a frozen snapshot of the outgoing scene is stored."""
        return self._from_snapshot is not None

    @property
    def loader_phase(self) -> int:
        """Current integer step driving the ``7x7`` pixel-matrix activity glyph."""
        return self._loader_phase

    @property
    def config(self) -> TransitionConfig:
        """Returns the ``TransitionConfig`` of the active or most recent transition."""
        return self._config

    def curtain_offset_x(self, viewport_width: int) -> int:
        """Computes the horizontal pixel offset of the full-screen transition curtain."""
        w = max(0, int(viewport_width))
        sign = 1.0 if self._config.direction == "left_to_right" else -1.0

        if self._phase == "enter":
            eased = ease_out_cubic(self.phase_progress)
            return int(round(lerp(-sign * float(w), 0.0, eased)))
        if self._phase == "hold":
            return 0
        if self._phase == "exit":
            eased = ease_in_out_cubic(self.phase_progress)
            return int(round(lerp(0.0, sign * float(w), eased)))
        return int(round(sign * float(w)))

    def _execute_load(self) -> None:
        """Invokes the registered scene load/init callback once while safely covered."""
        if self._load_executed:
            return
        self._load_executed = True
        callback = self._on_load
        self._on_load = None
        if callback is not None:
            callback()

    def _complete(self) -> None:
        """Transitions cleanly back to ``'idle'`` and releases snapshot/callbacks."""
        self._phase = "idle"
        self._phase_elapsed_s = 0.0
        self._from_snapshot = None
        self._on_load = None
        self._is_ready = None

    def start(
        self,
        from_snapshot: pygame.Surface | None,
        on_load: Callable[[], None],
        *,
        is_ready: Callable[[], bool] | None = None,
        config: TransitionConfig | None = None,
    ) -> None:
        """Starts a 3-step Slide-In -> Hold (Load) -> Slide-Out transition.

        Args:
            from_snapshot: Optional frozen snapshot of the outgoing scene displayed during Enter.
            on_load: Callback executed while the curtain is locked covering 100% of the screen.
            is_ready: Optional predicate polled during Hold; Exit waits until it returns True.
            config: Optional ``TransitionConfig`` overriding ``self.default_config``.
        """
        cfg = config if config is not None else self.default_config
        self._config = cfg

        if cfg.style == "none" or cfg.duration_s <= 0.0:
            self._load_executed = True
            self._complete()
            on_load()
            return

        self._from_snapshot = from_snapshot.copy() if from_snapshot is not None else None
        self._on_load = on_load
        self._is_ready = is_ready
        self._load_executed = False
        self._loader_clock_s = 0.0
        self._loader_phase = 0
        self._phase_elapsed_s = 0.0
        self._phase = "enter" if cfg.enter_duration_s > 0.0 else "hold"

    def update(self, dt: float) -> None:
        """Deterministically advances transition phases by ``dt`` seconds."""
        if self._phase == "idle":
            return

        remaining = max(0.0, float(dt))

        # Advance quantized 120 ms pixel-matrix activity loader
        self._loader_clock_s += remaining
        if AUTO_SOLVE_TICK_S > 0.0 and self._loader_clock_s >= AUTO_SOLVE_TICK_S:
            ticks = int(self._loader_clock_s // AUTO_SOLVE_TICK_S)
            self._loader_clock_s -= ticks * AUTO_SOLVE_TICK_S
            self._loader_phase = (self._loader_phase + ticks) % 64

        # Step 1: Enter (slide in until fully covering the viewport)
        if self._phase == "enter":
            enter_dur = max(0.0, self._config.enter_duration_s)
            if enter_dur <= 0.0:
                self._phase = "hold"
                self._phase_elapsed_s = 0.0
            else:
                need = enter_dur - self._phase_elapsed_s
                if remaining + _EPS < need:
                    self._phase_elapsed_s += remaining
                    return
                remaining = max(0.0, remaining - need)
                self._phase = "hold"
                self._phase_elapsed_s = 0.0

        # Step 2: Hold (remain 100% covered while loading/initializing the new scene)
        if self._phase == "hold":
            hold_dur = max(0.0, self._config.hold_duration_s)
            load_trigger_s = hold_dur * 0.25 if hold_dur > 0.0 else 0.0

            if (
                not self._load_executed
                and (self._phase_elapsed_s + remaining + _EPS) >= load_trigger_s
            ):
                self._execute_load()
                if self._phase != "hold":
                    return

            if hold_dur <= 0.0:
                ready = self._is_ready() if self._is_ready is not None else True
                if self._load_executed and ready:
                    self._phase = "exit"
                    self._phase_elapsed_s = 0.0
                else:
                    return
            else:
                need = hold_dur - self._phase_elapsed_s
                if remaining + _EPS < need:
                    self._phase_elapsed_s += remaining
                    return
                self._phase_elapsed_s = hold_dur
                if not self._load_executed:
                    self._execute_load()
                    if self._phase != "hold":
                        return
                ready = self._is_ready() if self._is_ready is not None else True
                if not ready:
                    return
                remaining = max(0.0, remaining - need)
                self._phase = "exit"
                self._phase_elapsed_s = 0.0

        # Step 3: Exit (continue sliding out in the same direction to reveal the new scene)
        if self._phase == "exit":
            exit_dur = max(0.0, self._config.exit_duration_s)
            if exit_dur <= 0.0:
                self._complete()
                return
            self._phase_elapsed_s += remaining
            if self._phase_elapsed_s + _EPS >= exit_dur:
                self._complete()

    def finish(self) -> None:
        """Immediately completes any active transition, ensuring ``on_load`` executes."""
        if self._phase == "idle":
            return
        if not self._load_executed:
            self._execute_load()
        self._complete()

    def render(self, surface: pygame.Surface) -> None:
        """Composites the active transition frame onto ``surface``."""
        if self._phase == "idle":
            return
        frame = TransitionFrame(
            phase=self._phase,
            phase_progress=self.phase_progress,
            progress=self.progress,
            offset_x=self.curtain_offset_x(surface.get_width()),
            loader_phase=self._loader_phase,
        )
        renderer = TRANSITION_RENDERERS.get(self._config.style, _render_slide_curtain)
        renderer(surface, self._from_snapshot, frame, self._config)
