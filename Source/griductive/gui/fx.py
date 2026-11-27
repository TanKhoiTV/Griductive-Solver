"""Deterministic 60 FPS mechanical-optical animation helpers for Griductive GUI (DESIGN.md §6).

Provides easing curves, quantized step timing, color/rect interpolation, and
micro-feedback math with zero wall-clock dependencies so animations stay crisp at
60 FPS and 100% deterministic in headless unit tests.
"""

from __future__ import annotations

import math

import pygame

from griductive.gui.theme import ColorRGB

# Animation timing budgets in seconds (DESIGN.md §6.2)
FLIP_DURATION_S: float = 0.260  # 260 ms (~16 frames @ 60 FPS)
PROOF_PULSE_DURATION_S: float = 0.200  # 200 ms (~12 frames)
RETICLE_SNAP_DURATION_S: float = 0.120  # 120 ms (~7 frames)
CLUE_SCAN_DURATION_S: float = 0.160  # 160 ms (~10 frames)
CLUE_BREATHE_PERIOD_S: float = 1.800  # 1.8 s smooth idle border breathing loop
REFUSAL_NOT_PROVABLE_DURATION_S: float = 0.220  # 220 ms (~13 frames, amber pulse, no shake)
REFUSAL_CONTRADICTED_DURATION_S: float = 0.240  # 240 ms (~14 frames, damped micro-shake)
REFUSAL_CARD_FLASH_DURATION_S: float = 0.140  # 140 ms (~8 frames, crimson card flash)
AUTO_SOLVE_TICK_S: float = 0.120  # 120 ms quantized pixel-matrix step clock
HOVER_DURATION_S: float = 0.070  # 70 ms (~4 frames, crisp hover inversion)
MODAL_WIPE_DURATION_S: float = 0.180  # 180 ms (~11 frames, full-width banner wipe)
MENU_INTRO_DURATION_S: float = 2.400  # 2.4 s (~144 frames, slow sequential Start Menu reveal)
SELECTOR_INTRO_DURATION_S: float = 0.450  # 450 ms sequential Puzzle Selector entrance cascade
BOARD_INTRO_DURATION_S: float = 0.450  # 450 ms tactical puzzle board entrance wave cascade
BUTTON_PRESS_PULSE_DURATION_S: float = 0.180  # 180 ms (~11 frames, optical click/confirm pulse)
BUTTON_SHEEN_DURATION_S: float = 0.280  # 280 ms (~17 frames, smooth button hover light-sweep)
MENU_MATRIX_CYCLE_S: float = 2.400  # 2.4 s calm ambient schematic patrol cadence
TRANSITION_ENTER_DURATION_S: float = 0.180  # 180 ms (~11 frames, full-screen slide in)
TRANSITION_HOLD_DURATION_S: float = 0.090  # 90 ms (~5-6 frames, covered load hold)
TRANSITION_EXIT_DURATION_S: float = 0.180  # 180 ms (~11 frames, full-screen slide out)


def clamp01(t: float) -> float:
    """Clamps a normalized progress value ``t`` into ``[0.0, 1.0]``."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return float(t)


def sub_progress(t: float, start: float, end: float) -> float:
    """Maps global normalized progress ``t`` into a local ``[0.0, 1.0]`` staggered window."""
    if end <= start:
        return 1.0 if t >= end else 0.0
    return clamp01((t - start) / (end - start))


def card_cascade_window(row: int, col: int, n: int) -> tuple[float, float]:
    """Calculates start and end time windows for a card at (row, col) in an n x n grid.

    Cards cascade in a diagonal wave from top-left (0, 0) to bottom-right (n-1, n-1)
    over the first ~92% of BOARD_INTRO_DURATION_S (DESIGN.md §6.2).
    """
    max_d = max(1, 2 * (n - 1))
    d = max(0, min(max_d, row + col))
    d_norm = d / float(max_d)
    start_t = 0.06 + d_norm * 0.42
    end_t = min(1.0, start_t + 0.44)
    return (start_t, end_t)


def ease_out_expo(t: float) -> float:
    """Exponential ease-out curve for crisp mechanical lock-on snaps (DESIGN.md §6.1)."""
    u = clamp01(t)
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    return 1.0 - (2.0 ** (-10.0 * u))


def ease_out_cubic(t: float) -> float:
    """Cubic ease-out curve for controlled deceleration without bounce (DESIGN.md §6.1)."""
    u = clamp01(t)
    inv = 1.0 - u
    return 1.0 - (inv * inv * inv)


def ease_in_out_cubic(t: float) -> float:
    """Cubic ease-in-out curve for smooth departure from rest and clean exit (DESIGN.md §6.1)."""
    u = clamp01(t)
    if u < 0.5:
        return 4.0 * u * u * u
    inv = -2.0 * u + 2.0
    return 1.0 - (inv * inv * inv) / 2.0


def quantized_step(t: float, steps: int) -> float:
    """Quantizes normalized progress ``t`` into discrete stepped levels (DESIGN.md §6.1)."""
    u = clamp01(t)
    if steps <= 0:
        return u
    if u >= 1.0:
        return 1.0
    return int(u * steps) / float(steps)


def lerp(a: float, b: float, t: float) -> float:
    """Linearly interpolates between ``a`` and ``b`` for ``t`` in ``[0.0, 1.0]``."""
    u = clamp01(t)
    return a + (b - a) * u


def lerp_color(c1: ColorRGB, c2: ColorRGB, t: float) -> ColorRGB:
    """Linearly interpolates between two RGB color tuples."""
    u = clamp01(t)
    r = max(0, min(255, int(round(c1[0] + (c2[0] - c1[0]) * u))))
    g = max(0, min(255, int(round(c1[1] + (c2[1] - c1[1]) * u))))
    b = max(0, min(255, int(round(c1[2] + (c2[2] - c1[2]) * u))))
    return (r, g, b)


def lerp_rect(r1: pygame.Rect, r2: pygame.Rect, t: float) -> pygame.Rect:
    """Linearly interpolates ``(x, y, width, height)`` between two ``pygame.Rect`` instances."""
    u = clamp01(t)
    x = int(round(r1.x + (r2.x - r1.x) * u))
    y = int(round(r1.y + (r2.y - r1.y) * u))
    w = max(1, int(round(r1.width + (r2.width - r1.width) * u)))
    h = max(1, int(round(r1.height + (r2.height - r1.height) * u)))
    return pygame.Rect(x, y, w, h)


def step_towards(current: float, target: float, max_delta: float) -> float:
    """Moves ``current`` toward ``target`` by at most ``max_delta`` without overshooting."""
    delta = max(0.0, float(max_delta))
    if current < target:
        return min(target, current + delta)
    if current > target:
        return max(target, current - delta)
    return target


def flip_scale(t: float) -> float:
    """Computes horizontal card-flip width factor with midpoint zero-crossing at ``t = 0.5``.

    First half (``0.0 -> 0.5``) compresses smoothly from ``1.0`` down to ``0.0``;
    second half (``0.5 -> 1.0``) unfolds via ``ease_out_cubic`` from ``0.0`` to ``1.0``.
    """
    u = clamp01(t)
    if u < 0.5:
        half = u / 0.5
        return max(0.0, 1.0 - half * half)
    half = (u - 0.5) / 0.5
    return ease_out_cubic(half)


def is_flip_flash_frame(t: float, half_window: float = 0.07) -> bool:
    """Returns True during the ~2-frame optical flash seam centered at midpoint ``t = 0.5``."""
    u = clamp01(t)
    return abs(u - 0.5) <= half_window


def damped_shake_offset(t: float, amplitude: float = 5.0, cycles: float = 3.0) -> int:
    """Returns damped horizontal micro-shake offset ``dx`` for ``CONTRADICTED`` refusal.

    Matches ``DESIGN.md`` §6.2: ``dx = sin(t * 6π) * 5 * (1 - t)`` (zero at ``t = 0`` and ``1``).
    """
    u = clamp01(t)
    if u <= 0.0 or u >= 1.0:
        return 0
    return int(round(math.sin(u * 2.0 * math.pi * cycles) * amplitude * (1.0 - u)))


def amber_pulse_alpha(t: float, min_alpha: int = 140, max_alpha: int = 255) -> int:
    """Returns Hazard Amber border pulse alpha ``255 -> 140 -> 255`` for ``NOT_PROVABLE``."""
    u = clamp01(t)
    dip = math.sin(u * math.pi)
    val = max_alpha - (max_alpha - min_alpha) * dip
    return max(0, min(255, int(round(val))))


def breathing_alpha(
    elapsed_s: float,
    period_s: float = CLUE_BREATHE_PERIOD_S,
    min_alpha: int = 185,
    max_alpha: int = 255,
) -> int:
    """Returns smooth sinusoidal breathing alpha in ``[min_alpha, max_alpha]`` (starts at peak)."""
    if period_s <= 0.0:
        return max_alpha
    phase = (elapsed_s / period_s) * 2.0 * math.pi + (math.pi / 2.0)
    wave = 0.5 + 0.5 * math.sin(phase)
    val = min_alpha + (max_alpha - min_alpha) * wave
    return max(0, min(255, int(round(val))))
