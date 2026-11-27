"""Unit tests for Phase 1 design system foundation: theme.py & primitives.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Ensure headless driver for Pygame in CI / test environments
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from griductive.gui import primitives, theme  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    """Initialises pygame once for all tests in module."""
    pygame.init()
    yield
    theme.clear_font_cache()
    pygame.quit()


def test_theme_graphic_realism_tokens_and_geometry():
    """Verifies core Graphic Realism color tokens, geometry constants, and legacy aliases."""
    assert theme.COLOR_BG == (11, 12, 14)
    assert theme.COLOR_SURFACE == (18, 20, 26)
    assert theme.COLOR_TEXT_PRIMARY == (236, 238, 242)
    assert theme.COLOR_VALUE_CHIP_BG == (184, 189, 199)
    assert theme.COLOR_ACCENT_LIME == (200, 255, 0)
    assert theme.COLOR_STATUS_INNOCENT == (0, 230, 118)
    assert theme.COLOR_STATUS_CRIMINAL == (255, 42, 66)
    assert theme.COLOR_REFUSAL_NOT_PROVABLE == (255, 184, 0)
    assert theme.COLOR_ACCENT_CYAN == (56, 189, 248)

    # Distinct refusal colors (Boundary 4 / §4.1 requirement)
    assert theme.COLOR_REFUSAL_NOT_PROVABLE != theme.COLOR_REFUSAL_CONTRADICTED
    assert theme.COLOR_REFUSAL_NOT_PROVABLE_BG != theme.COLOR_REFUSAL_CONTRADICTED_BG

    # Updated industrial geometry constants
    assert theme.CARD_CORNER_RADIUS == 2
    assert theme.HEADER_HEIGHT == 74
    assert theme.BOTTOM_BAR_HEIGHT == 32
    assert theme.INSPECTOR_PANEL_WIDTH == 270

    # Legacy aliases preserved for backward compatibility
    assert theme.COLOR_CARD_BORDER == theme.COLOR_SURFACE_BORDER
    assert theme.COLOR_TEXT_ACCENT == theme.COLOR_ACCENT_CYAN


def test_load_font_all_eleven_bundled_roles():
    """Loads all 11 bundled .ttf font roles and renders text cleanly."""
    assert len(theme.FONT_FILES) == 11
    theme.clear_font_cache()

    for role, filename in theme.FONT_FILES.items():
        assert (theme.FONTS_DIR / filename).is_file(), f"Missing bundled font: {filename}"
        font = theme.load_font(role, 14)
        assert isinstance(font, pygame.font.Font)
        surf = font.render("A1 // GRIDUCTIVE", True, theme.COLOR_TEXT_PRIMARY)
        assert surf.get_width() > 0
        assert surf.get_height() > 0


def test_load_font_caching_and_direct_filename():
    """Caches Font objects by (filename, size) and supports direct .ttf filenames."""
    theme.clear_font_cache()
    f1 = theme.load_font("mono_bold", 12)
    f2 = theme.load_font("mono_bold", 12)
    f3 = theme.load_font("JetBrainsMono-Bold.ttf", 12)
    f4 = theme.load_font("mono_bold", 16)

    assert f1 is f2
    assert f1 is f3
    assert f1 is not f4

    # Clamps non-positive sizes safely
    f_tiny = theme.load_font("ui", 0)
    assert isinstance(f_tiny, pygame.font.Font)


def test_load_font_survives_pygame_quit_and_reinit():
    """Automatically clears cached SDL_ttf handles on pygame.quit() to prevent stale pointers."""
    f_before = theme.load_font("wordmark", 20)
    assert f_before.render("BEFORE", True, theme.COLOR_TEXT_PRIMARY).get_width() > 0

    pygame.quit()
    pygame.init()

    f_after = theme.load_font("wordmark", 20)
    assert f_after is not f_before
    assert f_after.render("AFTER", True, theme.COLOR_TEXT_PRIMARY).get_width() > 0


def test_load_font_graceful_sysfont_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Falls back cleanly to SysFont when bundled font assets are missing or role is unknown."""
    theme.clear_font_cache()
    monkeypatch.setattr(theme, "FONTS_DIR", tmp_path / "missing_fonts_dir")

    for role in ("mono", "serif", "ui_bold", "display", "unknown_role"):
        font = theme.load_font(role, 13)
        assert isinstance(font, pygame.font.Font)
        rendered = font.render("FALLBACK", True, theme.COLOR_TEXT_PRIMARY)
        assert rendered.get_width() > 0

    theme.clear_font_cache()


def test_draw_crosshairs_renders_marks_and_center():
    """Draws corner crosshairs and optional center watermark onto a headless surface."""
    surface = pygame.Surface((200, 120))
    surface.fill(theme.COLOR_BG)
    rect = pygame.Rect(10, 10, 180, 100)

    primitives.draw_crosshairs(
        surface,
        rect,
        inset=14,
        size=12,
        color=theme.COLOR_ACCENT_CYAN,
        center_mark=True,
    )

    # Top-left corner crosshair center is at (24, 24)
    assert surface.get_at((24, 24))[:3] == theme.COLOR_ACCENT_CYAN
    # Center watermark at rect.center
    assert surface.get_at(rect.center)[:3] == theme.COLOR_ACCENT_CYAN
    # Unrelated interior pixel remains background
    assert surface.get_at((60, 60))[:3] == theme.COLOR_BG

    # Zero-sized rect is a safe no-op
    primitives.draw_crosshairs(surface, pygame.Rect(0, 0, 0, 0))


def test_draw_reticle_renders_brackets_and_halo():
    """Draws 4-corner L-brackets with a 1px dark outer halo around the target rect."""
    surface = pygame.Surface((200, 160))
    bg = (40, 50, 60)
    surface.fill(bg)
    target = pygame.Rect(40, 40, 80, 60)

    primitives.draw_reticle(surface, target, arm=10, thickness=2, padding=2)

    # Outer top-left corner is at (38, 38) -> bracket color
    assert surface.get_at((38, 38))[:3] == theme.COLOR_RETICLE
    # 1px outside top-left corner at (37, 37) -> halo color
    assert surface.get_at((37, 37))[:3] == theme.COLOR_RETICLE_HALO
    # Center of target remains untouched
    assert surface.get_at(target.center)[:3] == bg

    # Works without halo and on degenerate rects
    primitives.draw_reticle(surface, target, halo_color=None)
    primitives.draw_reticle(surface, pygame.Rect(0, 0, 0, 0))


def test_draw_keycap_single_and_wide_labels():
    """Draws compact inverted keycap pills with dynamic width for longer labels."""
    surface = pygame.Surface((240, 80))
    surface.fill(theme.COLOR_BG)

    r_single = primitives.draw_keycap(surface, (10, 10), "A")
    assert r_single.topleft == (10, 10)
    assert r_single.height == 16
    assert r_single.width >= 16

    r_wide = primitives.draw_keycap(
        surface,
        (120, 40),
        "LMB",
        bg_color=theme.COLOR_INK_DARK,
        text_color=theme.COLOR_ACCENT_LIME,
        border_color=theme.COLOR_ACCENT_LIME,
        center=True,
    )
    assert r_wide.center == (120, 40)
    assert r_wide.width > r_single.width


def test_draw_diagonal_stripes_respects_clipping():
    """Draws 45-degree matte stripes strictly clipped to target rect and restores surface clip."""
    surface = pygame.Surface((200, 120))
    surface.fill(theme.COLOR_BG)
    outer_clip = pygame.Rect(0, 0, 200, 120)
    surface.set_clip(outer_clip)

    stripe_rect = pygame.Rect(40, 20, 100, 60)
    primitives.draw_diagonal_stripes(
        surface,
        stripe_rect,
        stripe_color=theme.COLOR_STRIPE_ALT,
        bg_color=theme.COLOR_STRIPE_BASE,
        stride=16,
        stripe_width=6,
        offset=4,
    )

    # Surface clip must be restored
    assert surface.get_clip() == outer_clip

    # Outside target rect must remain untouched
    assert surface.get_at((10, 10))[:3] == theme.COLOR_BG
    assert surface.get_at((180, 100))[:3] == theme.COLOR_BG

    # Inside target rect must contain both stripe and base colors
    seen_colors = {
        surface.get_at((x, stripe_rect.centery))[:3]
        for x in range(stripe_rect.left, stripe_rect.right)
    }
    assert theme.COLOR_STRIPE_BASE in seen_colors
    assert theme.COLOR_STRIPE_ALT in seen_colors

    # Safe no-op on empty rect
    primitives.draw_diagonal_stripes(surface, pygame.Rect(0, 0, 0, 10))


def test_draw_pixel_loader_deterministic_phases():
    """Renders 7x7 pixel-matrix emblem with shifting Acid Lime pixels across phases."""
    s0 = pygame.Surface((80, 80))
    s1 = pygame.Surface((80, 80))
    s0.fill(theme.COLOR_BG)
    s1.fill(theme.COLOR_BG)

    r0 = primitives.draw_pixel_loader(s0, (10, 10), phase=0)
    r1 = primitives.draw_pixel_loader(s1, (10, 10), phase=1)

    # 7 * 3 + 6 * 1 = 27px
    assert r0 == pygame.Rect(10, 10, 27, 27)
    assert r0 == r1

    lime_p0 = {
        (x, y)
        for x in range(r0.left, r0.right)
        for y in range(r0.top, r0.bottom)
        if s0.get_at((x, y))[:3] == theme.COLOR_ACCENT_LIME
    }
    lime_p1 = {
        (x, y)
        for x in range(r1.left, r1.right)
        for y in range(r1.top, r1.bottom)
        if s1.get_at((x, y))[:3] == theme.COLOR_ACCENT_LIME
    }
    inactive_p0 = {
        (x, y)
        for x in range(r0.left, r0.right)
        for y in range(r0.top, r0.bottom)
        if s0.get_at((x, y))[:3] == theme.COLOR_PIXEL_INACTIVE
    }

    assert len(lime_p0) > 0
    assert len(inactive_p0) > 0
    assert lime_p0 != lime_p1

    # Edge case: tiny 2x2 centered loader
    r_small = primitives.draw_pixel_loader(s0, (60, 60), phase=3, grid_size=2, center=True)
    assert r_small.center == (60, 60)


def test_boundary_no_logic_import_in_theme_and_primitives():
    """Ensures theme and primitives obey Boundary 4 (no griductive.logic imports)."""
    for mod_name in ("griductive.gui.theme", "griductive.gui.primitives"):
        mod = sys.modules[mod_name]
        for attr_name in dir(mod):
            attr = getattr(mod, attr_name)
            if hasattr(attr, "__module__") and attr.__module__:
                assert "griductive.logic" not in attr.__module__
