"""Procedural Graphic Realism drawing primitives for the Griductive GUI (DESIGN.md §4)."""

from __future__ import annotations

import pygame

from griductive.gui.theme import (
    COLOR_ACCENT_LIME,
    COLOR_GRID_CROSSHAIR,
    COLOR_INK_DARK,
    COLOR_INVERT_BG,
    COLOR_PIXEL_INACTIVE,
    COLOR_RETICLE,
    COLOR_RETICLE_HALO,
    COLOR_STRIPE_ALT,
    CONTROL_CORNER_RADIUS,
    ColorRGB,
    load_font,
)


def draw_crosshair(
    surface: pygame.Surface,
    center: tuple[int, int],
    size: int = 12,
    color: ColorRGB = COLOR_GRID_CROSSHAIR,
    thickness: int = 1,
) -> None:
    """Draws a single crisp `+` registration crosshair centered at ``center``.

    Args:
        surface: Target Pygame surface.
        center: Center ``(x, y)`` pixel coordinate.
        size: Total span of each arm in pixels (default 12px).
        color: RGB line color.
        thickness: Stroke width in pixels (default 1px).
    """
    if size <= 0 or thickness <= 0:
        return

    cx, cy = int(center[0]), int(center[1])
    half = size // 2
    t = max(1, int(thickness))
    offset = t // 2

    horiz = pygame.Rect(cx - half, cy - offset, size, t)
    vert = pygame.Rect(cx - offset, cy - half, t, size)
    pygame.draw.rect(surface, color, horiz)
    pygame.draw.rect(surface, color, vert)


def draw_crosshairs(
    surface: pygame.Surface,
    rect: pygame.Rect,
    inset: int = 14,
    size: int = 12,
    color: ColorRGB = COLOR_GRID_CROSSHAIR,
    thickness: int = 1,
    center_mark: bool = False,
) -> None:
    """Draws four corner `+` registration crosshairs inside ``rect``.

    Args:
        surface: Target Pygame surface.
        rect: Bounding container rectangle.
        inset: Pixel inset from each corner of ``rect`` (default 14px).
        size: Total span of each crosshair in pixels (default 12px).
        color: RGB stroke color.
        thickness: Stroke width in pixels (default 1px).
        center_mark: If True, also draws a centered `+` watermark inside ``rect``.
    """
    if rect.width <= 0 or rect.height <= 0 or size <= 0:
        return

    inset_x = min(max(0, inset), rect.width // 2)
    inset_y = min(max(0, inset), rect.height // 2)

    corners = (
        (rect.left + inset_x, rect.top + inset_y),
        (rect.right - inset_x - 1, rect.top + inset_y),
        (rect.left + inset_x, rect.bottom - inset_y - 1),
        (rect.right - inset_x - 1, rect.bottom - inset_y - 1),
    )
    for pt in corners:
        draw_crosshair(surface, pt, size=size, color=color, thickness=thickness)

    if center_mark:
        draw_crosshair(surface, rect.center, size=size, color=color, thickness=thickness)


def draw_reticle(
    surface: pygame.Surface,
    rect: pygame.Rect,
    arm: int = 10,
    thickness: int = 2,
    padding: int = 2,
    color: ColorRGB = COLOR_RETICLE,
    halo_color: ColorRGB | None = COLOR_RETICLE_HALO,
) -> None:
    """Draws the signature 4-corner L-bracket selection reticle (`┌ ┐ / └ ┘`).

    Args:
        surface: Target Pygame surface.
        rect: Target element bounds.
        arm: Bracket arm length in pixels (default 10px).
        thickness: Bracket stroke thickness in pixels (default 2px).
        padding: Outward offset around ``rect`` in pixels (default 2px).
        color: Primary bracket RGB color (default stark white ``#F4F5F7``).
        halo_color: Optional 1px outer contrast halo color (default obsidian ``#0B0C0E``).
    """
    if rect.width <= 0 or rect.height <= 0 or arm <= 0 or thickness <= 0:
        return

    outer = rect.inflate(padding * 2, padding * 2)
    if outer.width <= 0 or outer.height <= 0:
        return

    arm_x = max(1, min(int(arm), outer.width // 2))
    arm_y = max(1, min(int(arm), outer.height // 2))
    t = max(1, min(int(thickness), arm_x, arm_y))

    segments = (
        # Top-left ┌
        pygame.Rect(outer.left, outer.top, arm_x, t),
        pygame.Rect(outer.left, outer.top, t, arm_y),
        # Top-right ┐
        pygame.Rect(outer.right - arm_x, outer.top, arm_x, t),
        pygame.Rect(outer.right - t, outer.top, t, arm_y),
        # Bottom-left └
        pygame.Rect(outer.left, outer.bottom - t, arm_x, t),
        pygame.Rect(outer.left, outer.bottom - arm_y, t, arm_y),
        # Bottom-right ┘
        pygame.Rect(outer.right - arm_x, outer.bottom - t, arm_x, t),
        pygame.Rect(outer.right - t, outer.bottom - arm_y, t, arm_y),
    )

    if halo_color is not None:
        for seg in segments:
            pygame.draw.rect(surface, halo_color, seg.inflate(2, 2))

    for seg in segments:
        pygame.draw.rect(surface, color, seg)


def draw_keycap(
    surface: pygame.Surface,
    pos: tuple[int, int],
    label: str,
    bg_color: ColorRGB = COLOR_INVERT_BG,
    text_color: ColorRGB = COLOR_INK_DARK,
    border_color: ColorRGB | None = None,
    height: int = 16,
    min_width: int = 16,
    padding_x: int = 4,
    border_radius: int = CONTROL_CORNER_RADIUS,
    font_size: int = 10,
    center: bool = False,
) -> pygame.Rect:
    """Draws a compact inverted keycap hint pill (e.g. ``[L]``, ``[A]``, ``[LMB]``).

    Args:
        surface: Target Pygame surface.
        pos: Top-left ``(x, y)`` position, or center coordinate when ``center=True``.
        label: Keycap text label.
        bg_color: Pill fill color.
        text_color: Keycap text color.
        border_color: Optional 1px border color.
        height: Pill height in pixels (default 16px).
        min_width: Minimum pill width in pixels (default 16px).
        padding_x: Horizontal text padding inside the pill.
        border_radius: Corner radius in pixels (default 2px).
        font_size: Monospace bold font size in pixels.
        center: If True, interpret ``pos`` as the pill center instead of top-left.

    Returns:
        The drawn ``pygame.Rect`` of the keycap pill.
    """
    font = load_font("mono_bold", font_size)
    text_surf = font.render(label, True, text_color)

    width = max(int(min_width), text_surf.get_width() + int(padding_x) * 2)
    pill_height = max(1, int(height))

    rect = pygame.Rect(0, 0, width, pill_height)
    if center:
        rect.center = (int(pos[0]), int(pos[1]))
    else:
        rect.topleft = (int(pos[0]), int(pos[1]))

    pygame.draw.rect(surface, bg_color, rect, border_radius=border_radius)
    if border_color is not None:
        pygame.draw.rect(surface, border_color, rect, width=1, border_radius=border_radius)

    text_rect = text_surf.get_rect(center=rect.center)
    surface.blit(text_surf, text_rect)
    return rect


def draw_diagonal_stripes(
    surface: pygame.Surface,
    rect: pygame.Rect,
    stripe_color: ColorRGB = COLOR_STRIPE_ALT,
    bg_color: ColorRGB | None = None,
    stride: int = 16,
    stripe_width: int = 6,
    offset: int = 0,
) -> None:
    """Draws clipped 45-degree matte diagonal stripes inside ``rect``.

    Preserves the surface's previous clip rectangle after rendering.

    Args:
        surface: Target Pygame surface.
        rect: Target region to fill with stripes.
        stripe_color: RGB color for the diagonal stripes.
        bg_color: Optional solid background fill drawn before the stripes.
        stride: Pixel repetition interval between stripe leading edges (default 16px).
        stripe_width: Horizontal width of each diagonal stripe band (default 6px).
        offset: Horizontal phase offset in pixels (useful for banner wipe animations).
    """
    if rect.width <= 0 or rect.height <= 0 or stride <= 0 or stripe_width <= 0:
        return

    prev_clip = surface.get_clip()
    active_clip = rect.clip(prev_clip)
    if active_clip.width <= 0 or active_clip.height <= 0:
        return

    surface.set_clip(active_clip)
    try:
        if bg_color is not None:
            pygame.draw.rect(surface, bg_color, rect)

        h = rect.height
        phase_shift = int(offset) % stride
        x_start = rect.left - h - stride + phase_shift
        x_end = rect.right + stride

        for x in range(x_start, x_end + 1, stride):
            poly = (
                (x, rect.bottom),
                (x + stripe_width, rect.bottom),
                (x + stripe_width + h, rect.top),
                (x + h, rect.top),
            )
            pygame.draw.polygon(surface, stripe_color, poly)
    finally:
        surface.set_clip(prev_clip)


def _orbital_pixel_path(grid_size: int) -> list[tuple[int, int]]:
    """Builds a deterministic clockwise ring path inside a ``grid_size x grid_size`` matrix."""
    if grid_size < 3:
        return [(c, r) for r in range(grid_size) for c in range(grid_size)]

    inset = 1 if grid_size >= 5 else 0
    lo = inset
    hi = grid_size - 1 - inset
    path: list[tuple[int, int]] = []

    for c in range(lo, hi + 1):
        path.append((c, lo))
    for r in range(lo + 1, hi + 1):
        path.append((hi, r))
    for c in range(hi - 1, lo - 1, -1):
        path.append((c, hi))
    for r in range(hi - 1, lo, -1):
        path.append((lo, r))
    return path


def draw_pixel_loader(
    surface: pygame.Surface,
    pos: tuple[int, int],
    phase: int = 0,
    grid_size: int = 7,
    pixel_size: int = 3,
    gap: int = 1,
    inactive_color: ColorRGB = COLOR_PIXEL_INACTIVE,
    active_color: ColorRGB = COLOR_ACCENT_LIME,
    center: bool = False,
) -> pygame.Rect:
    """Draws a procedural pixel-matrix activity emblem with quantized Acid Lime pixels.

    Args:
        surface: Target Pygame surface.
        pos: Top-left ``(x, y)`` position, or center coordinate when ``center=True``.
        phase: Integer animation step driving the deterministic Acid Lime pixel pattern.
        grid_size: Matrix dimension (default 7 for a 7x7 emblem).
        pixel_size: Side length of each square pixel in px (default 3px).
        gap: Gap between pixels in px (default 1px).
        inactive_color: Muted base square color (default ``#4E5566``).
        active_color: Highlight square color (default Acid Lime ``#C8FF00``).
        center: If True, interpret ``pos`` as the emblem center.

    Returns:
        The bounding ``pygame.Rect`` of the drawn pixel matrix.
    """
    n = max(1, int(grid_size))
    p = max(1, int(pixel_size))
    g = max(0, int(gap))

    total = n * p + (n - 1) * g
    bounds = pygame.Rect(0, 0, total, total)
    if center:
        bounds.center = (int(pos[0]), int(pos[1]))
    else:
        bounds.topleft = (int(pos[0]), int(pos[1]))

    path = _orbital_pixel_path(n)
    active_cells: set[tuple[int, int]] = set()
    if path:
        step = int(phase)
        trail = min(3, len(path))
        for i in range(trail):
            active_cells.add(path[(step - i) % len(path)])
        if n >= 3 and step % 2 == 0:
            active_cells.add((n // 2, n // 2))

    stride = p + g
    for row in range(n):
        py = bounds.top + row * stride
        for col in range(n):
            px = bounds.left + col * stride
            color = active_color if (col, row) in active_cells else inactive_color
            pygame.draw.rect(surface, color, pygame.Rect(px, py, p, p))

    return bounds
