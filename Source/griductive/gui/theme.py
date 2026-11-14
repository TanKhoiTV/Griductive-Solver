"""Visual theme, colors, and layout constants for the Griductive GUI."""

from __future__ import annotations

# Window configuration
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 760
WINDOW_TITLE = "Griductive Solver"
FPS = 60

# Palette - Modern crisp dark/slate aesthetic
COLOR_BG = (24, 26, 37)  # Deep slate background
COLOR_SURFACE = (33, 37, 53)  # Panel surface
COLOR_SURFACE_BORDER = (53, 59, 84)  # Panel border

# Header & labels
COLOR_HEADER_BG = (42, 47, 68)
COLOR_TEXT_PRIMARY = (235, 240, 250)
COLOR_TEXT_MUTED = (145, 155, 180)
COLOR_TEXT_ACCENT = (110, 175, 255)

# Card colors
COLOR_CARD_BG = (38, 43, 62)
COLOR_CARD_BORDER = (65, 74, 105)
COLOR_CARD_BACK = (45, 52, 75)
COLOR_CARD_BACK_ACCENT = (60, 70, 100)

# Status colors (§4.1)
COLOR_STATUS_CRIMINAL = (235, 75, 75)  # Red for criminal
COLOR_STATUS_CRIMINAL_BG = (70, 25, 30)
COLOR_STATUS_INNOCENT = (45, 200, 115)  # Green for innocent
COLOR_STATUS_INNOCENT_BG = (20, 60, 40)
COLOR_STATUS_UNSOLVED = (120, 130, 155)  # Slate for unsolved
COLOR_STATUS_UNSOLVED_BG = (45, 50, 70)

# Highlight overlays (Boundary 4, clue highlighting)
COLOR_HIGHLIGHT_BORDER = (255, 205, 50)
COLOR_HIGHLIGHT_FILL = (255, 215, 0, 50)  # RGBA fill

# Board layout margins
GRID_TOP_MARGIN = 100
GRID_LEFT_MARGIN = 60
GRID_HEADER_SIZE = 32  # Header cell height/width for A, B, C... and 1, 2, 3...
CARD_PADDING = 8
CARD_CORNER_RADIUS = 8
