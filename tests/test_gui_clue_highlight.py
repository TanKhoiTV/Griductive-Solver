"""Unit tests for GUI clue highlighting (§4.1, Issue #49, Boundary 4)."""

from __future__ import annotations

import os

import pygame

from griductive.core.contracts import (
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
)
from griductive.gui.app import GriductiveApp
from griductive.gui.board import BoardRenderer
from griductive.gui.theme import COLOR_ACCENT_CYAN, COLOR_ACCENT_LIME

# Ensure headless video driver
os.environ["SDL_VIDEODRIVER"] = "dummy"


def make_test_state_with_clues() -> PublicState:
    """Creates a 3x3 PublicState with different clue templates (fact, binary, counting)."""
    cells = (
        CellInfo("A1", "Alice", "Doctor"),
        CellInfo("B1", "Bob", "Judge"),
        CellInfo("C1", "Charlie", "Merchant"),
        CellInfo("A2", "David", "Blacksmith"),
        CellInfo("B2", "Emma", "Scholar"),
        CellInfo("C2", "Frank", "Guard"),
        CellInfo("A3", "Grace", "Farmer"),
        CellInfo("B3", "Henry", "Baker"),
        CellInfo("C3", "Ivy", "Innkeeper"),
    )

    # A1: binary clue referencing 2 cells
    clue_same = Clue(
        id="A1",
        kind="same",
        region_cells=("A2", "C3"),
    )
    # B2: counting clue referencing full row 2 (3 cells)
    clue_count = Clue(
        id="B2",
        kind="exactly",
        region_cells=("A2", "B2", "C2"),
        k=1,
    )
    # C1: fact clue referencing 1 cell
    clue_fact = Clue(
        id="C1",
        kind="fact",
        region_cells=("B3",),
        status="criminal",
    )

    revealed = (
        RevealedCard(cell="A1", status="innocent", clue=clue_same),
        RevealedCard(cell="B2", status="innocent", clue=clue_count),
        RevealedCard(cell="C1", status="criminal", clue=clue_fact),
    )

    return PublicState(
        n=3,
        cells=cells,
        revealed=revealed,
        proved=(("A1", "innocent"), ("B2", "innocent"), ("C1", "criminal")),
        unsolved=("B1", "A2", "C2", "A3", "B3", "C3"),
    )


def test_select_binary_clue_highlights_referenced_pair():
    """Selecting a revealed binary clue highlights exactly its 2 referenced cells (§4.1, #49)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    # Select A1 (whose clue references A2 and C3)
    app.select_cell("A1")

    assert app.selected_clue is not None
    assert app.selected_clue.id == "A1"
    assert app.selected_clue.kind == "same"

    # Highlighted set matches clue.region_cells directly (Boundary 4)
    assert app.highlight_cells == {"A2", "C3"}
    assert "A2" in app.highlight_cells
    assert "C3" in app.highlight_cells
    assert len(app.highlight_cells) == 2


def test_select_counting_clue_highlights_whole_region():
    """Counting clue highlights its entire region rather than a sample (§3.2, §4.1, Issue #49)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    # Select B2 (whose clue counts in row 2: A2, B2, C2)
    app.select_cell("B2")

    assert app.selected_clue is not None
    assert app.selected_clue.id == "B2"
    assert app.selected_clue.kind == "exactly"

    # Must highlight the whole region of 3 cells
    expected_region = {"A2", "B2", "C2"}
    assert app.highlight_cells == expected_region
    assert len(app.highlight_cells) == 3


def test_select_fact_clue_highlights_single_cell():
    """Fact clue highlights its single target cell (§4.1, Issue #49)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    # Select C1 (fact clue targeting B3)
    app.select_cell("C1")

    assert app.selected_clue is not None
    assert app.highlight_cells == {"B3"}


def test_select_clue_direct_method():
    """Directly calling select_clue sets highlighted region cells (Boundary 4)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    clue = BoardRenderer.get_revealed_clue("A1", state)
    assert clue is not None

    app.select_clue(clue)
    assert app.selected_clue == clue
    assert app.highlight_cells == set(clue.region_cells)

    # Clearing clue deselects highlights
    app.select_clue(None)
    assert app.selected_clue is None
    assert len(app.highlight_cells) == 0


def test_select_unrevealed_card_does_not_reveal_clue_region():
    """Selecting an unrevealed card focuses the card without leaking hidden regions (B1, B4)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    # B1 is unsolved and unrevealed
    assert not BoardRenderer.is_cell_revealed("B1", state)

    app.select_cell("B1")

    assert app.selected_cell == "B1"
    assert app.selected_clue is None
    # Highlights only the selected card itself for verdict action, no clue regions
    assert app.highlight_cells == {"B1"}


def test_deselect_clears_highlights():
    """Setting selected cell to None clears all highlights (§4.1)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    app.select_cell("B2")
    assert len(app.highlight_cells) > 0

    app.select_cell(None)
    assert app.selected_cell is None
    assert app.selected_clue is None
    assert len(app.highlight_cells) == 0


def test_rendering_with_highlights_active():
    """Renderer draws highlighted cards and selected source card without error (§4.1)."""
    state = make_test_state_with_clues()
    app = GriductiveApp(state=state)

    app.select_cell("B2")
    surface = pygame.Surface((1100, 760))

    # Must render smoothly with active region highlights and card focus
    app.board_renderer.render(
        surface,
        state,
        highlight_cells=app.highlight_cells,
        selected_cell=app.selected_cell,
        clue_source_cell=app.selected_clue.id if app.selected_clue else None,
    )
    # Referenced region cell A2 receives Electric Cyan perimeter highlight
    a2_rect = app.board_renderer.get_cell_rect("A2")
    assert a2_rect is not None
    assert surface.get_at((a2_rect.left, a2_rect.centery))[:3] == COLOR_ACCENT_CYAN

    # Active clue source card B2 displays an Acid Lime pip inside its clue box
    b2_rect = app.board_renderer.get_cell_rect("B2")
    assert b2_rect is not None
    b2_has_lime_pip = any(
        surface.get_at((x, y))[:3] == COLOR_ACCENT_LIME
        for x in range(b2_rect.right - 22, b2_rect.right - 6)
        for y in range(b2_rect.top + 45, b2_rect.bottom - 10)
    )
    assert b2_has_lime_pip

    app.render_frame()


def test_accepted_verdict_immediately_highlights_newly_revealed_clue_region():
    """Proving the selected unsolved cell immediately highlights its newly revealed clue region."""
    from griductive.core.contracts import VerdictResult

    initial = make_test_state_with_clues()
    b3_clue = Clue(id="B3", kind="same", region_cells=("A3", "B3"))

    class _SingleRevealEngine:
        def __init__(self, state: PublicState) -> None:
            self.state = state

        def public_state(self) -> PublicState:
            return self.state

        def submit_verdict(self, cell: str, status: str) -> VerdictResult:
            if cell == "B3" and status == "innocent":
                self.state = PublicState(
                    n=self.state.n,
                    cells=self.state.cells,
                    revealed=self.state.revealed + (RevealedCard("B3", "innocent", b3_clue),),
                    proved=self.state.proved + (("B3", "innocent"),),
                    unsolved=tuple(c for c in self.state.unsolved if c != "B3"),
                )
                return VerdictResult(cell="B3", verdict="ACCEPTED", status="innocent")
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

    app = GriductiveApp(engine=_SingleRevealEngine(initial))

    # Select unsolved cell B3 before submitting verdict
    app.select_cell("B3")
    assert app.selected_clue is None
    assert app.highlight_cells == {"B3"}

    # Prove B3 innocent: highlight_cells & selected_clue must refresh without re-clicking B3
    result = app.submit_verdict("B3", "innocent")
    assert result is not None and result.verdict == "ACCEPTED"
    assert app.selected_cell == "B3"
    assert app.selected_clue == b3_clue
    assert app.highlight_cells == {"A3", "B3"}

    # Finish flip & scan animations and confirm A3 renders with Electric Cyan perimeter
    app.finish_animations()
    surface = pygame.Surface((1100, 760))
    app.board_renderer.render(
        surface,
        app.state,
        highlight_cells=app.highlight_cells,
        selected_cell=app.selected_cell,
        clue_source_cell=app.selected_clue.id if app.selected_clue else None,
        advance_animations=False,
    )
    a3_rect = app.board_renderer.get_cell_rect("A3")
    assert a3_rect is not None
    assert surface.get_at((a3_rect.left, a3_rect.centery))[:3] == COLOR_ACCENT_CYAN


def test_boundary_b4_no_grammar_parsing_in_view():
    """Boundary 4: GUI must never parse clue grammar or import solver logic."""
    import sys

    import griductive.gui.app  # noqa: F401
    import griductive.gui.board  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
