"""Visual theme, Graphic Realism color tokens, geometry, and font loader for Griductive GUI."""

from __future__ import annotations

from pathlib import Path

import pygame

ColorRGB = tuple[int, int, int]
ColorRGBA = tuple[int, int, int, int]

# Window configuration
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 760
WINDOW_TITLE = "Griductive Solver"
FPS = 60

# Base & surface neutrals (Graphic Realism / Tactical Deduction Terminal — DESIGN.md §2.1)
COLOR_BG: ColorRGB = (11, 12, 14)  # #0B0C0E — Root void obsidian canvas
COLOR_HEADER_BG: ColorRGB = (15, 17, 21)  # #0F1115 — Top control bar
COLOR_FOOTER_BG: ColorRGB = (13, 14, 18)  # #0D0E12 — Bottom shortcut footer & log inset
COLOR_SURFACE: ColorRGB = (18, 20, 26)  # #12141A — Panel & modal backdrop surface
COLOR_SURFACE_INSPECTOR: ColorRGB = (16, 18, 24)  # #101218 — Side inspector & recessed clue box
COLOR_SURFACE_ELEVATED: ColorRGB = (26, 29, 37)  # #1A1D25 — Telemetry rows & secondary controls
COLOR_SURFACE_BORDER: ColorRGB = (38, 42, 52)  # #262A34 — Default 1px structural hairlines
COLOR_BORDER_STRONG: ColorRGB = (63, 69, 84)  # #3F4554 — Emphasized borders & hovered neutrals
COLOR_GRID_CROSSHAIR: ColorRGB = (34, 38, 48)  # #222630 — Registration crosshairs (+)
COLOR_STRIPE_BASE: ColorRGB = (12, 14, 18)  # #0C0E12 — Diagonal stripe background base
COLOR_STRIPE_ALT: ColorRGB = (20, 23, 31)  # #14171F — Diagonal matte 45-degree stripe fill

# Card surfaces
COLOR_CARD_BACK: ColorRGB = (21, 24, 32)  # #151820 — Face-down (UNSOLVED) card body
COLOR_CARD_BACK_ACCENT: ColorRGB = (31, 36, 48)  # #1F2430 — Face-down inner frame / watermark
COLOR_CARD_BG: ColorRGB = (23, 26, 34)  # #171A22 — Face-up (REVEALED) card body
COLOR_CARD_BORDER: ColorRGB = COLOR_SURFACE_BORDER  # Legacy alias preserved for compatibility

# High-contrast ink & inverted surfaces (DESIGN.md §2.2)
COLOR_TEXT_PRIMARY: ColorRGB = (236, 238, 242)  # #ECEEF2 — Chalk white primary text
COLOR_TEXT_SECONDARY: ColorRGB = (167, 174, 189)  # #A7AEBD — Professions & coordinate headers
COLOR_TEXT_MUTED: ColorRGB = (99, 106, 123)  # #636A7B — Metadata serials & disabled labels
COLOR_INK_DARK: ColorRGB = (11, 12, 14)  # #0B0C0E — Dark ink on bright / silver fills
COLOR_INVERT_BG: ColorRGB = (236, 238, 242)  # #ECEEF2 — Inverted controls & keycaps
COLOR_VALUE_CHIP_BG: ColorRGB = (184, 189, 199)  # #B8BDC7 — Split-row telemetry silver chip

# Signature system accent — Acid Lime (DESIGN.md §2.3)
COLOR_ACCENT_LIME: ColorRGB = (200, 255, 0)  # #C8FF00 — Hero AUTO SOLVE CTA & active markers
COLOR_ACCENT_LIME_HOVER: ColorRGB = (219, 255, 82)  # #DBFF52 — Acid Lime CTA hover
COLOR_ACCENT_LIME_BG: ColorRGB = (31, 38, 11)  # #1F260B — Dark Acid Lime banner tint

# Electric Cyan, reticle & tactical loader accents
COLOR_ACCENT_CYAN: ColorRGB = (56, 189, 248)  # #38BDF8 — Clue highlights & HINT control
COLOR_ACCENT_CYAN_BG: ColorRGB = (18, 30, 38)  # #121E26 — Tinted cyan control rest fill
COLOR_TEXT_ACCENT: ColorRGB = COLOR_ACCENT_CYAN  # Legacy alias mapped to Electric Cyan
COLOR_RETICLE: ColorRGB = (244, 245, 247)  # #F4F5F7 — Stark white 4-corner bracket reticle
COLOR_RETICLE_HALO: ColorRGB = COLOR_INK_DARK  # #0B0C0E — 1px outer halo around reticle
COLOR_PIXEL_INACTIVE: ColorRGB = (78, 85, 102)  # #4E5566 — Muted slate pixel-matrix cell

# Semantic domain colors — Status (§4.1, DESIGN.md §2.4)
COLOR_STATUS_INNOCENT: ColorRGB = (0, 230, 118)  # #00E676 — Signal Mint
COLOR_STATUS_INNOCENT_BG: ColorRGB = (13, 38, 26)  # #0D261A — Signal Mint dark surface tint
COLOR_STATUS_CRIMINAL: ColorRGB = (255, 42, 66)  # #FF2A42 — Signal Crimson
COLOR_STATUS_CRIMINAL_BG: ColorRGB = (45, 14, 20)  # #2D0E14 — Signal Crimson dark surface tint
COLOR_STATUS_UNSOLVED: ColorRGB = (110, 118, 135)  # #6E7687 — Tactical Slate
COLOR_STATUS_UNSOLVED_BG: ColorRGB = COLOR_CARD_BACK  # #151820

# Verdict feedback & refusal colors (§4.1, Issue #47, DESIGN.md §2.4)
COLOR_VERDICT_ACCEPTED: ColorRGB = COLOR_STATUS_INNOCENT  # Signal Mint
COLOR_VERDICT_ACCEPTED_BG: ColorRGB = COLOR_STATUS_INNOCENT_BG
COLOR_REFUSAL_NOT_PROVABLE: ColorRGB = (255, 184, 0)  # #FFB800 — Hazard Amber (speculative)
COLOR_REFUSAL_NOT_PROVABLE_BG: ColorRGB = (43, 32, 9)  # #2B2009 — Hazard Amber dark surface tint
COLOR_REFUSAL_CONTRADICTED: ColorRGB = COLOR_STATUS_CRIMINAL  # Signal Crimson (contradiction)
COLOR_REFUSAL_CONTRADICTED_BG: ColorRGB = COLOR_STATUS_CRIMINAL_BG

# Verdict submission button colors
COLOR_BTN_INNOCENT: ColorRGB = COLOR_STATUS_INNOCENT_BG
COLOR_BTN_INNOCENT_HOVER: ColorRGB = COLOR_STATUS_INNOCENT
COLOR_BTN_CRIMINAL: ColorRGB = COLOR_STATUS_CRIMINAL_BG
COLOR_BTN_CRIMINAL_HOVER: ColorRGB = COLOR_STATUS_CRIMINAL
COLOR_BTN_DISABLED: ColorRGB = (23, 26, 34)  # #171A22
COLOR_BTN_DISABLED_BORDER: ColorRGB = (35, 39, 50)  # #232732
COLOR_BTN_DISABLED_TEXT: ColorRGB = (77, 83, 99)  # #4D5363
COLOR_BTN_TEXT: ColorRGB = (255, 255, 255)

# Four Controls button colors (§4.1, Issue #50, DESIGN.md §5.1)
COLOR_BTN_CONTROL: ColorRGB = COLOR_SURFACE_ELEVATED  # #1A1D25
COLOR_BTN_CONTROL_HOVER: ColorRGB = (36, 40, 52)  # #242834
COLOR_BTN_CONTROL_ACTIVE: ColorRGB = COLOR_ACCENT_LIME_BG  # #1F260B
COLOR_BTN_CONTROL_BORDER: ColorRGB = (46, 52, 66)  # #2E3442

# Highlight overlays (Boundary 4, clue highlighting & hints)
COLOR_HIGHLIGHT_BORDER: ColorRGB = COLOR_ACCENT_CYAN  # #38BDF8 Electric Cyan
COLOR_HIGHLIGHT_FILL: ColorRGBA = (56, 189, 248, 34)  # Translucent cyan wash
COLOR_HINT_BORDER: ColorRGB = COLOR_ACCENT_LIME  # #C8FF00 Acid Lime forced-cell outline

# Procedural character avatar tokens (Graphic Realism calibrated palettes — DESIGN.md §2.5)
COLOR_AVATAR_BG: ColorRGB = (14, 17, 23)  # #0E1117 — Recessed portrait frame well
COLOR_AVATAR_HALO: ColorRGB = (29, 34, 46)  # #1D222E — Circular backplate for silhouette contrast
COLOR_AVATAR_FRAME: ColorRGB = COLOR_SURFACE_BORDER  # #262A34 — Default 1px portrait outline
COLOR_AVATAR_FEATURE_DARK: ColorRGB = (22, 25, 34)  # #161922 — Crisp eyes & facial linework
COLOR_AVATAR_SPECULAR: ColorRGB = COLOR_TEXT_PRIMARY  # #ECEEF2 — Eye catchlight & hair highlight
COLOR_AVATAR_MOUTH: ColorRGB = (148, 86, 84)  # #945654 — Muted editorial mouth accent

AVATAR_SKIN_PALETTE: tuple[ColorRGB, ...] = (
    (238, 206, 184),  # #EECEB8 — Porcelain Warm
    (226, 188, 158),  # #E2BC9E — Light Sand
    (210, 166, 132),  # #D2A684 — Warm Ochre
    (186, 138, 104),  # #BA8A68 — Golden Bronze
    (154, 106, 78),  # #9A6A4E — Deep Sienna
    (118, 78, 58),  # #764E3A — Rich Umber
)

AVATAR_HAIR_PALETTE: tuple[ColorRGB, ...] = (
    (42, 46, 58),  # #2A2E3A — Graphite Jet
    (68, 49, 40),  # #443128 — Espresso Roast
    (108, 72, 49),  # #6C4831 — Chestnut Brown
    (146, 76, 52),  # #924C34 — Muted Auburn
    (184, 150, 96),  # #B89660 — Editorial Honey
    (122, 130, 146),  # #7A8292 — Steel Ash
    (196, 202, 214),  # #C4CAD6 — Tactical Silver
)

AVATAR_SHIRT_PALETTE_MALE: tuple[ColorRGB, ...] = (
    (54, 78, 108),  # #364E6C — Steel Navy
    (58, 92, 96),  # #3A5C60 — Tactical Petrol
    (72, 86, 64),  # #485640 — Field Olive
    (84, 62, 74),  # #543E4A — Oxblood Slate
    (68, 74, 90),  # #444A5A — Graphite Slate
    (108, 86, 62),  # #6C563E — Khaki Bronze
)

AVATAR_SHIRT_PALETTE_FEMALE: tuple[ColorRGB, ...] = (
    (66, 106, 118),  # #426A76 — Dusty Teal
    (106, 68, 96),  # #6A4460 — Editorial Plum
    (132, 76, 84),  # #844C54 — Muted Rose
    (74, 92, 124),  # #4A5C7C — Cadet Blue
    (138, 104, 68),  # #8A6844 — Warm Ochre
    (74, 98, 88),  # #4A6258 — Sage Slate
)

AVATAR_SHIRT_PALETTE_NEUTRAL: tuple[ColorRGB, ...] = (
    (64, 94, 114),  # #405E72 — Slate Petrol
    (82, 96, 78),  # #52604E — Muted Sage
    (86, 82, 108),  # #56526C — Dusk Indigo
    (124, 96, 68),  # #7C6044 — Warm Sand
    (76, 84, 98),  # #4C5462 — Tactical Iron
    (112, 76, 82),  # #704C52 — Terracotta Slate
)

AVATAR_SHIRT_ACCENT_PALETTE: tuple[ColorRGB, ...] = (
    COLOR_VALUE_CHIP_BG,  # #B8BDC7 — Technical Silver
    COLOR_TEXT_SECONDARY,  # #A7AEBD — Slate Silver
    (132, 152, 174),  # #8498AE — Muted Steel
    (196, 184, 166),  # #C4B8A6 — Warm Chalk
    (44, 50, 62),  # #2C323E — Deep Collar Charcoal
)

# Shell & board layout geometry (DESIGN.md §4–5)
HEADER_HEIGHT = 74
HEADER_TICKER_HEIGHT = 22
BOTTOM_BAR_HEIGHT = 32
INSPECTOR_PANEL_WIDTH = 270

GRID_TOP_MARGIN = 100
GRID_LEFT_MARGIN = 60
GRID_HEADER_SIZE = 32  # Header cell height/width for A, B, C... and 1, 2, 3...
CARD_PADDING = 8
CARD_CORNER_RADIUS = 2
CONTROL_CORNER_RADIUS = 2

# Bundled static Google Fonts (DESIGN.md §3.2)
FONTS_DIR: Path = Path(__file__).resolve().parent / "assets" / "fonts"

FONT_FILES: dict[str, str] = {
    "wordmark": "BarlowCondensed-ExtraBold.ttf",
    "wordmark_bold": "BarlowCondensed-Bold.ttf",
    "display": "Oxanium-Bold.ttf",
    "display_semibold": "Oxanium-SemiBold.ttf",
    "serif": "PlayfairDisplay-SemiBold.ttf",
    "serif_medium": "PlayfairDisplay-Medium.ttf",
    "ui": "SpaceGrotesk-Medium.ttf",
    "ui_bold": "SpaceGrotesk-Bold.ttf",
    "mono": "JetBrainsMono-Regular.ttf",
    "mono_medium": "JetBrainsMono-Medium.ttf",
    "mono_bold": "JetBrainsMono-Bold.ttf",
}

_FONT_CACHE: dict[tuple[str, int], pygame.font.Font] = {}
_QUIT_HOOK_REGISTERED = False


def clear_font_cache() -> None:
    """Clears the cached Pygame font objects."""
    _FONT_CACHE.clear()


def _on_pygame_quit() -> None:
    """Clears cached SDL_ttf font handles before Pygame shuts down."""
    global _QUIT_HOOK_REGISTERED
    _FONT_CACHE.clear()
    _QUIT_HOOK_REGISTERED = False


def _ensure_quit_hook() -> None:
    """Registers the font-cache cleanup callback for the active Pygame session."""
    global _QUIT_HOOK_REGISTERED
    if not _QUIT_HOOK_REGISTERED:
        pygame.register_quit(_on_pygame_quit)
        _QUIT_HOOK_REGISTERED = True


def _fallback_sysfont(role: str, size: int) -> pygame.font.Font:
    """Loads a graceful system-font fallback when bundled .ttf assets are unavailable."""
    is_bold = role.endswith(("_bold", "_semibold")) or role in {"wordmark", "display", "serif"}
    if role.startswith("mono") or "JetBrainsMono" in role:
        family = "consolas,dejavusansmono,monospace"
    elif role.startswith("serif") or "PlayfairDisplay" in role:
        family = "georgia,timesnewroman,serif"
    else:
        family = "segoeui,arial,dejavusans"

    try:
        return pygame.font.SysFont(family, size, bold=is_bold)
    except (pygame.error, OSError):
        return pygame.font.Font(None, size)


def load_font(role: str, size: int) -> pygame.font.Font:
    """Loads and caches a bundled font by semantic role or filename, with SysFont fallback.

    Args:
        role: Semantic role key in ``FONT_FILES`` (e.g. ``"display"``, ``"wordmark"``,
            ``"serif"``, ``"ui"``, ``"ui_bold"``, ``"mono"``, ``"mono_bold"``) or a direct
            ``.ttf`` filename under ``FONTS_DIR``.
        size: Font pixel size (clamped to at least 1).

    Returns:
        A ready-to-render ``pygame.font.Font`` instance.
    """
    if not pygame.font.get_init():
        _FONT_CACHE.clear()
        pygame.font.init()
    _ensure_quit_hook()

    clamped_size = max(1, int(size))
    filename = FONT_FILES.get(role, role)
    cache_key = (filename, clamped_size)

    cached = _FONT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    font: pygame.font.Font | None = None
    if filename.lower().endswith(".ttf"):
        font_path = FONTS_DIR / filename
        if font_path.is_file():
            try:
                font = pygame.font.Font(str(font_path), clamped_size)
            except (FileNotFoundError, OSError, pygame.error):
                font = None

    if font is None:
        font = _fallback_sysfont(role, clamped_size)

    _FONT_CACHE[cache_key] = font
    return font
