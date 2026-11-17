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
from griductive.gui.clue_view import format_clue_text  # noqa: E402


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
