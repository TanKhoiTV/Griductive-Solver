"""Modular, easily customizable scene transition animations (60 FPS deterministic).

Designed so transition style, timing, accent color, and custom effects can be swapped or
refined later with minimal edits:
- Change ``DEFAULT_TRANSITION_CONFIG`` below to switch the global transition style or duration.
- Add a new renderer function matching ``TransitionRenderer`` and register it in
  ``TRANSITION_RENDERERS`` to introduce custom scene-transition effects.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pygame

from griductive.gui.fx import clamp01, ease_out_cubic, ease_out_expo, lerp
from griductive.gui.primitives import draw_diagonal_stripes
from griductive.gui.theme import (
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_STRIPE_ALT,
    COLOR_STRIPE_BASE,
    COLOR_SURFACE_BORDER,
    ColorRGB,
)

TransitionStyle = Literal["shutter_wipe", "fade", "slide_left", "scanline_wipe", "none"]


@dataclass(frozen=True)
class TransitionConfig:
    """Tunable parameters for a scene transition.

    Edit ``DEFAULT_TRANSITION_CONFIG`` (or pass a custom config to ``SceneTransition.start``)
    to change transition feel without touching screen or app code.
    """

    style: TransitionStyle = "shutter_wipe"
    duration_s: float = 0.280  # 280 ms (~17 frames @ 60 FPS)
    accent_color: ColorRGB = COLOR_ACCENT_LIME
    show_stripes: bool = True


# Global default transition preset — swap style/duration here to customize globally.
DEFAULT_TRANSITION_CONFIG = TransitionConfig(
    style="shutter_wipe",
    duration_s=0.280,
    accent_color=COLOR_ACCENT_LIME,
    show_stripes=True,
)


TransitionRenderer = Callable[
    [pygame.Surface, pygame.Surface | None, float, TransitionConfig],
    None,
]


def _render_shutter_wipe(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    progress: float,
    config: TransitionConfig,
) -> None:
    """Two-phase Graphic Realism horizontal shutter wipe with optical accent edge.

    - Phase 1 (``0.0 -> 0.5``): Shutter sweeps left-to-right covering the old scene.
    - Midpoint (``0.5``): App swaps active scene underneath.
    - Phase 2 (``0.5 -> 1.0``): Shutter sweeps away left-to-right uncovering the new scene.
    """
    w, h = surface.get_size()
    t = clamp01(progress)

    if t < 0.5:
        if from_snapshot is not None:
            surface.blit(from_snapshot, (0, 0))
        phase_t = ease_out_cubic(t / 0.5)
        shutter_w = int(round(w * phase_t))
        shutter_rect = pygame.Rect(0, 0, shutter_w, h)
        edge_x = max(0, shutter_rect.right - 2)
        stripe_offset = int(round(lerp(24.0, 0.0, phase_t)))
    else:
        phase_t = ease_out_cubic((t - 0.5) / 0.5)
        left_x = int(round(w * phase_t))
        shutter_rect = pygame.Rect(left_x, 0, max(0, w - left_x), h)
        edge_x = shutter_rect.left
        stripe_offset = int(round(lerp(0.0, -24.0, phase_t)))

    if shutter_rect.width <= 0:
        return

    if config.show_stripes:
        draw_diagonal_stripes(
            surface,
            shutter_rect,
            stripe_color=COLOR_STRIPE_ALT,
            bg_color=COLOR_STRIPE_BASE,
            stride=16,
            stripe_width=6,
            offset=stripe_offset,
        )
    else:
        pygame.draw.rect(surface, COLOR_BG, shutter_rect)

    # Crisp 2px optical leading beam + 1px structural hairline
    pygame.draw.rect(surface, config.accent_color, pygame.Rect(edge_x, 0, 2, h))
    hair_x = max(0, edge_x - 2) if t < 0.5 else min(w - 1, edge_x + 2)
    pygame.draw.line(surface, COLOR_SURFACE_BORDER, (hair_x, 0), (hair_x, h), width=1)


def _render_fade(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    progress: float,
    config: TransitionConfig,
) -> None:
    """Smooth obsidian cross-fade through ``COLOR_BG``."""
    t = clamp01(progress)
    if t < 0.5:
        if from_snapshot is not None:
            surface.blit(from_snapshot, (0, 0))
        alpha = int(round(255 * ease_out_cubic(t / 0.5)))
    else:
        alpha = int(round(255 * (1.0 - ease_out_cubic((t - 0.5) / 0.5))))

    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((*COLOR_BG, max(0, min(255, alpha))))
    surface.blit(veil, (0, 0))


def _render_slide_left(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    progress: float,
    config: TransitionConfig,
) -> None:
    """Horizontal push slide from old scene snapshot to live new scene."""
    w, h = surface.get_size()
    t = ease_out_expo(clamp01(progress))
    if from_snapshot is None:
        return

    # Capture current live scene so both surfaces can be composited cleanly
    to_snapshot = surface.copy()
    offset = int(round(w * t))

    surface.fill(COLOR_BG)
    surface.blit(from_snapshot, (-offset, 0))
    surface.blit(to_snapshot, (w - offset, 0))

    seam_x = w - offset
    if 0 <= seam_x < w:
        pygame.draw.rect(surface, config.accent_color, pygame.Rect(seam_x - 1, 0, 2, h))


def _render_scanline_wipe(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    progress: float,
    config: TransitionConfig,
) -> None:
    """Top-to-bottom optical scanline sweep revealing the live new scene over the old one."""
    w, h = surface.get_size()
    t = ease_out_cubic(clamp01(progress))
    split_y = int(round(h * t))

    if from_snapshot is not None and split_y < h:
        remaining = pygame.Rect(0, split_y, w, h - split_y)
        surface.blit(from_snapshot, (0, split_y), area=remaining)

    if 0 < split_y < h:
        pygame.draw.rect(surface, config.accent_color, pygame.Rect(0, split_y - 1, w, 2))


def _render_none(
    surface: pygame.Surface,
    from_snapshot: pygame.Surface | None,
    progress: float,
    config: TransitionConfig,
) -> None:
    """No-op transition renderer for instant scene changes."""


# Pluggable style registry — add or override entries to customize transitions easily.
TRANSITION_RENDERERS: dict[str, TransitionRenderer] = {
    "shutter_wipe": _render_shutter_wipe,
    "fade": _render_fade,
    "slide_left": _render_slide_left,
    "scanline_wipe": _render_scanline_wipe,
    "none": _render_none,
}


class SceneTransition:
    """Stateful deterministic controller driving smooth transitions between app screens."""

    def __init__(self, default_config: TransitionConfig = DEFAULT_TRANSITION_CONFIG) -> None:
        self.default_config = default_config
        self._active: bool = False
        self._progress: float = 1.0
        self._midpoint_fired: bool = True
        self._config: TransitionConfig = default_config
        self._from_snapshot: pygame.Surface | None = None
        self._on_midpoint: Callable[[], None] | None = None

    @property
    def is_active(self) -> bool:
        """Returns True while a scene transition animation is playing."""
        return self._active

    @property
    def progress(self) -> float:
        """Normalized transition progress in ``[0.0, 1.0]``."""
        return self._progress

    @property
    def midpoint_fired(self) -> bool:
        """Returns True once the target scene swap callback has executed."""
        return self._midpoint_fired

    @property
    def config(self) -> TransitionConfig:
        """Returns the ``TransitionConfig`` of the active or most recent transition."""
        return self._config

    def start(
        self,
        from_snapshot: pygame.Surface | None,
        on_midpoint: Callable[[], None],
        *,
        config: TransitionConfig | None = None,
    ) -> None:
        """Begins a transition from ``from_snapshot``, firing ``on_midpoint`` at the swap point.

        For ``slide_left`` and ``scanline_wipe`` (which composite old & new scenes simultaneously),
        ``on_midpoint`` fires immediately so the new scene is live from frame 0 while the old
        snapshot slides/wipes away. For two-phase transitions (``shutter_wipe``, ``fade``),
        ``on_midpoint`` fires cleanly at ``progress >= 0.5``.
        """
        cfg = config if config is not None else self.default_config
        self._config = cfg

        if cfg.style == "none" or cfg.duration_s <= 0.0:
            self._active = False
            self._progress = 1.0
            self._midpoint_fired = True
            self._from_snapshot = None
            self._on_midpoint = None
            on_midpoint()
            return

        self._from_snapshot = from_snapshot.copy() if from_snapshot is not None else None
        self._on_midpoint = on_midpoint
        self._progress = 0.0
        self._active = True

        # Single-phase live composite transitions need the new scene active immediately
        if cfg.style in ("slide_left", "scanline_wipe"):
            self._midpoint_fired = True
            self._on_midpoint = None
            on_midpoint()
        else:
            self._midpoint_fired = False

    def update(self, dt: float) -> None:
        """Deterministically advances transition progress by ``dt`` seconds."""
        if not self._active:
            return
        elapsed = max(0.0, float(dt))
        duration = max(1e-6, self._config.duration_s)
        self._progress = min(1.0, self._progress + (elapsed / duration))

        if not self._midpoint_fired and self._progress >= 0.5:
            self._midpoint_fired = True
            callback = self._on_midpoint
            self._on_midpoint = None
            if callback is not None:
                callback()

        if self._progress >= 1.0:
            self._active = False
            self._from_snapshot = None
            self._on_midpoint = None

    def finish(self) -> None:
        """Immediately completes any active transition, ensuring ``on_midpoint`` executes."""
        if not self._active:
            return
        if not self._midpoint_fired:
            self._midpoint_fired = True
            callback = self._on_midpoint
            self._on_midpoint = None
            if callback is not None:
                callback()
        self._progress = 1.0
        self._active = False
        self._from_snapshot = None
        self._on_midpoint = None

    def render(self, surface: pygame.Surface) -> None:
        """Composites the active transition frame onto ``surface``."""
        if not self._active:
            return
        renderer = TRANSITION_RENDERERS.get(self._config.style, _render_shutter_wipe)
        renderer(surface, self._from_snapshot, self._progress, self._config)
