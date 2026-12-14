"""Unit tests for GUI board rendering (§4.1, Issue #46, Boundary 1, Boundary 4)."""

from __future__ import annotations

import os
import sys

import pytest

# Ensure headless driver for Pygame in test environments
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from griductive.core.contracts import (  # noqa: E402
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
)
from griductive.gui.board import BoardRenderer  # noqa: E402
from griductive.gui.clue_view import (  # noqa: E402
    format_clue_text,
    is_operator_line,
    wrap_clue_lines,
)
from griductive.gui.fx import (  # noqa: E402
    BOARD_INTRO_DURATION_S,
    card_cascade_window,
)
from griductive.gui.theme import (  # noqa: E402
    COLOR_ACCENT_LIME,
    COLOR_HINT_BORDER,
    COLOR_RETICLE,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_INNOCENT,
    load_font,
)


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    """Initialises pygame once for all tests in module."""
    pygame.init()
    yield
    pygame.quit()


def make_sample_3x3_state() -> PublicState:
    """Creates a sample 3x3 PublicState with mixed revealed, proved and face-down cards."""
    cells = (
        CellInfo("A1", "Alice", "Baker"),
        CellInfo("B1", "Bob", "Blacksmith"),
        CellInfo("C1", "Charlie", "Clerk"),
        CellInfo("A2", "Diana", "Doctor"),
        CellInfo("B2", "Edward", "Engineer"),
        CellInfo("C2", "Fiona", "Farmer"),
        CellInfo("A3", "George", "Guard"),
        CellInfo("B3", "Hannah", "Hunter"),
        CellInfo("C3", "Ian", "Innkeeper"),
    )

    clue_a1 = Clue(
        id="A1",
        kind="fact",
        region_cells=("C2",),
        status="criminal",
    )
    clue_b2 = Clue(
        id="B2",
        kind="same",
        region_cells=("A2", "B3"),
    )

    revealed = (
        RevealedCard(cell="A1", status="innocent", clue=clue_a1),
        RevealedCard(cell="B2", status="innocent", clue=clue_b2),
    )

    proved = (
        ("A1", "innocent"),
        ("C2", "criminal"),
    )

    unsolved = ("B1", "C1", "A2", "B2", "A3", "B3", "C3")

    return PublicState(
        n=3,
        cells=cells,
        revealed=revealed,
        proved=proved,
        unsolved=unsolved,
    )


def test_board_layout_cells_count():
    """Calculates exactly n x n cell rectangles matching standard coordinates."""
    renderer = BoardRenderer()
    renderer.calculate_layout(n=3)

    expected_cells = {
        "A1",
        "B1",
        "C1",
        "A2",
        "B2",
        "C2",
        "A3",
        "B3",
        "C3",
    }
    assert set(renderer._cell_rects.keys()) == expected_cells


def test_board_layout_4x4():
    """Calculates 16 cells for a 4x4 grid."""
    renderer = BoardRenderer()
    renderer.calculate_layout(n=4)
    assert len(renderer._cell_rects) == 16
    assert "A1" in renderer._cell_rects
    assert "D4" in renderer._cell_rects


def test_board_layout_and_render_5x5():
    """Calculates and renders a compact 5x5 board cleanly without errors."""
    cells = tuple(
        CellInfo(f"{chr(65 + c)}{r}", f"Char{r}{c}", "Engineer")
        for r in range(1, 6)
        for c in range(5)
    )
    revealed = (
        RevealedCard("A1", "innocent", Clue("A1", "same", ("A1", "B2"))),
        RevealedCard("E5", "criminal", Clue("E5", "at_least", ("D4", "E4", "D5", "E5"), k=2)),
    )
    state = PublicState(
        n=5,
        cells=cells,
        revealed=revealed,
        proved=(("A1", "innocent"), ("E5", "criminal")),
        unsolved=tuple(c.id for c in cells if c.id not in {"A1", "E5"}),
    )
    surface = pygame.Surface((1100, 760))
    renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
    renderer.render(
        surface,
        state,
        highlight_cells={"A1", "B2"},
        selected_cell="A1",
        hint_cell="C3",
        clue_source_cell="A1",
    )
    assert len(renderer._cell_rects) == 25
    assert renderer.get_cell_rect("E5") is not None


def test_board_semantic_bands_reticle_and_hint_overlay():
    """Renders semantic header bands, stark white reticle, and Acid Lime hint marker."""
    surface = pygame.Surface((1100, 760))
    renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
    state = make_sample_3x3_state()

    renderer.render(
        surface,
        state,
        highlight_cells={"B2"},
        selected_cell="A1",
        hint_cell="B1",
        clue_source_cell="A1",
    )

    a1 = renderer.get_cell_rect("A1")
    b1 = renderer.get_cell_rect("B1")
    c2 = renderer.get_cell_rect("C2")
    assert a1 is not None and b1 is not None and c2 is not None

    # A1 is proved innocent -> solid Signal Mint top header band
    assert surface.get_at((a1.centerx, a1.top + 4))[:3] == COLOR_STATUS_INNOCENT
    # C2 is proved criminal -> solid Signal Crimson top header band
    assert surface.get_at((c2.centerx, c2.top + 4))[:3] == COLOR_STATUS_CRIMINAL
    # Reticle bracket corner sits 2px outside selected cell A1
    assert surface.get_at((a1.left - 2, a1.top - 2))[:3] == COLOR_RETICLE
    # Hinted cell B1 has Acid Lime perimeter outline
    assert surface.get_at((b1.centerx, b1.bottom - 1))[:3] == COLOR_HINT_BORDER
    # Active column A tick highlights in Acid Lime
    tick_pixels = [
        surface.get_at((a1.centerx, y))[:3]
        for y in range(renderer.bounds.y, a1.top)
    ]
    assert COLOR_ACCENT_LIME in tick_pixels


def test_clue_wrapping_and_operator_emphasis():
    """Wraps long clue strings cleanly and tags operator lines for Electric Cyan emphasis."""
    font = load_font("mono", 10)
    assert is_operator_line("FACT:", 0) is True
    assert is_operator_line("EXACTLY 2", 0) is True
    assert is_operator_line("in 4 cells", 1) is False

    wrapped = wrap_clue_lines(
        ["SAME STATUS:", "A1 & B2 and some extra long description text"],
        font,
        max_width=90,
        max_lines=3,
    )
    assert len(wrapped) <= 3
    assert wrapped[0] == ("SAME STATUS:", True)
    assert all(not is_op for _, is_op in wrapped[1:])


def test_board_render_success():
    """Renders a 3x3 board onto a surface without errors."""
    surface = pygame.Surface((1100, 760))
    renderer = BoardRenderer()
    state = make_sample_3x3_state()

    # Must render without throwing any exceptions
    renderer.render(surface, state, highlight_cells={"C2"})

    # Check cell rect lookup
    c2_rect = renderer.get_cell_rect("C2")
    assert c2_rect is not None
    assert c2_rect.width > 50
    assert c2_rect.height > 50


def test_cell_at_hit_test():
    """Hit-testing maps screen coordinates to the correct cell id."""
    renderer = BoardRenderer()
    renderer.calculate_layout(n=3)

    b2_rect = renderer.get_cell_rect("B2")
    assert b2_rect is not None

    # Center of B2 must collide with B2
    assert renderer.cell_at(b2_rect.center) == "B2"

    # Outside the board must return None
    assert renderer.cell_at((5, 5)) is None


def test_clue_formatter_kinds():
    """Tests formatting of different clue templates."""
    c_fact = Clue("A1", "fact", ("B1",), status="innocent")
    assert format_clue_text(c_fact) == ["FACT:", "B1 is INNOCENT"]

    c_same = Clue("A2", "same", ("B1", "C1"))
    assert format_clue_text(c_same) == ["SAME STATUS:", "B1 & C1"]

    c_diff = Clue("A3", "different", ("A1", "B2"))
    assert format_clue_text(c_diff) == ["DIFFERENT:", "A1 != B2"]

    c_count = Clue("B1", "exactly", ("A1", "A2", "A3"), k=2)
    assert format_clue_text(c_count) == ["EXACTLY 2", "in 3 cells"]


def test_compound_formatter_shows_both_branches_in_one_line():
    """A compound clue must expose both the criminal and innocent branches compactly."""
    clue = Clue(
        "A1",
        "compound",
        ("A1", "A2", "B2", "C2", "D2"),
        payload={
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 2},
            "guard_cells": ("A1",),
            "body_cells": ("A2", "B2", "C2", "D2"),
            "if_criminal": {"type": "at_least", "k": 2},
            "if_innocent": {"type": "at_most", "k": 1},
        },
    )
    lines = format_clue_text(clue)
    assert lines == ["COMPOUND:", "A1 CRIM>=2 INN<=1", "in ROW 2"]
    branch_line = lines[1]
    assert "CRIM" in branch_line and "INN" in branch_line


def test_boundary_no_logic_import():
    """Verifies GUI never imports from griductive.logic (Boundary 4)."""
    gui_modules = [m for m in sys.modules if m.startswith("griductive.gui")]
    for mod_name in gui_modules:
        mod = sys.modules[mod_name]
        for attr_name in dir(mod):
            attr = getattr(mod, attr_name)
            if hasattr(attr, "__module__") and attr.__module__:
                assert "griductive.logic" not in attr.__module__, (
                    f"Forbidden import: {mod_name} imported from {attr.__module__}"
                )


def test_board_intro_cascade_lifecycle():
    """Verifies board entrance cascade initial state, progression, and finish_animations."""
    renderer = BoardRenderer()
    assert renderer.intro_progress == 1.0
    assert not renderer.is_intro_animating()

    renderer.trigger_intro_cascade()
    assert renderer.intro_progress == 0.0
    assert renderer.is_intro_animating()

    renderer.update_animations(dt=BOARD_INTRO_DURATION_S / 2.0)
    assert 0.45 < renderer.intro_progress < 0.55
    assert renderer.is_intro_animating()

    renderer.update_animations(dt=BOARD_INTRO_DURATION_S)
    assert renderer.intro_progress == 1.0
    assert not renderer.is_intro_animating()

    # Trigger and immediately finish
    renderer.trigger_intro_cascade()
    assert renderer.is_intro_animating()
    renderer.finish_animations()
    assert renderer.intro_progress == 1.0
    assert not renderer.is_intro_animating()


def test_board_cascade_diagonal_window_math():
    """Validates diagonal wave cascade timing windows across 3x3, 4x4, and 5x5 boards."""
    for n in (3, 4, 5):
        windows = {}
        for row in range(n):
            for col in range(n):
                start_t, end_t = card_cascade_window(row, col, n)
                assert 0.0 <= start_t < end_t <= 1.0
                windows[(row, col)] = (start_t, end_t)

        # Top-left card (A1) must start earliest
        assert windows[(0, 0)][0] < windows[(n - 1, n - 1)][0]
        # Cards on the same diagonal (row + col) must share identical windows
        if n >= 3:
            assert windows[(0, 2)] == windows[(1, 1)] == windows[(2, 0)]


def test_board_render_during_intro_headless():
    """Renders board during various stages of intro cascade without crashing in headless mode."""
    renderer = BoardRenderer()
    state = make_sample_3x3_state()
    surf = pygame.Surface((1100, 760))

    renderer.trigger_intro_cascade()
    for step_frac in (0.0, 0.25, 0.50, 0.75, 1.0):
        renderer._intro_progress = step_frac
        renderer.render(
            surf,
            state,
            selected_cell="A1",
            advance_animations=False,
        )


def test_board_intro_cascade_boundary_4_no_hidden_leaks():
    """Unrevealed cards strictly display face-down motif during all intro frames (Boundary 4)."""
    renderer = BoardRenderer()
    state = make_sample_3x3_state()
    surf = pygame.Surface((1100, 760))

    renderer.trigger_intro_cascade()
    for step_frac in (0.1, 0.3, 0.6, 0.9):
        renderer._intro_progress = step_frac
        renderer.render(surf, state, advance_animations=False)
        # Unrevealed card B1 must remain face-down throughout intro
        assert not renderer.is_cell_revealed("B1", state)
        assert renderer.get_revealed_clue("B1", state) is None
