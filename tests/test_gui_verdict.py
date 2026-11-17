"""Unit tests for GUI verdict submission and refusal feedback (§4.1, Issue #47)."""

from __future__ import annotations

import os

import pygame

from griductive.core.contracts import (
    Cell,
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.gui.app import GriductiveApp
from griductive.gui.theme import (
    COLOR_REFUSAL_CONTRADICTED,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_VERDICT_ACCEPTED,
)
from griductive.gui.verdict_panel import VerdictFeedback, VerdictPanel

# Force headless dummy video driver
os.environ["SDL_VIDEODRIVER"] = "dummy"


def make_test_public_state() -> PublicState:
    """Creates a controlled 3x3 PublicState for verdict tests."""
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
    revealed = (
        RevealedCard(
            "A1",
            "innocent",
            Clue(id="A1", kind="same", region_cells=("A1", "B2")),
        ),
    )
    return PublicState(
        n=3,
        cells=cells,
        revealed=revealed,
        proved=(("A1", "innocent"),),
        unsolved=("B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
    )


class MockEngine:
    """Mock GameEngine tracking public state and handling verdicts."""

    def __init__(self, initial_state: PublicState) -> None:
        self.state = initial_state
        self.submitted_calls: list[tuple[Cell, Status]] = []

    def public_state(self) -> PublicState:
        return self.state

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        self.submitted_calls.append((cell, status))

        if cell == "B2" and status == "innocent":
            new_proved = tuple(list(self.state.proved) + [(cell, status)])
            new_unsolved = tuple(c for c in self.state.unsolved if c != cell)
            self.state = PublicState(
                n=self.state.n,
                cells=self.state.cells,
                revealed=self.state.revealed,
                proved=new_proved,
                unsolved=new_unsolved,
            )
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)

        if cell == "B2" and status == "criminal":
            # Direct contradiction of Alice's clue
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        # Any other cell is not yet provable
        return VerdictResult(cell=cell, verdict="NOT_PROVABLE")


def test_verdict_feedback_distinction():
    """Verifies that NOT_PROVABLE and CONTRADICTED refusals are distinctly formatted (§4.1)."""
    fb_acc = VerdictFeedback(
        cell="B2",
        character_name="Emma",
        status="innocent",
        verdict="ACCEPTED",
    )
    fb_np = VerdictFeedback(
        cell="C2",
        character_name="Frank",
        status="criminal",
        verdict="NOT_PROVABLE",
    )
    fb_con = VerdictFeedback(
        cell="B2",
        character_name="Emma",
        status="criminal",
        verdict="CONTRADICTED",
    )

    # 1. Category titles must differ
    assert "ACCEPTED" in fb_acc.title
    assert "NOT PROVABLE" in fb_np.title
    assert "CONTRADICTED" in fb_con.title
    assert fb_np.title != fb_con.title

    # 2. Badges must differ
    assert fb_np.badge_icon != fb_con.badge_icon

    # 3. Colors must be distinct and match outcome semantics
    assert fb_acc.color_border == COLOR_VERDICT_ACCEPTED
    assert fb_np.color_border == COLOR_REFUSAL_NOT_PROVABLE
    assert fb_con.color_border == COLOR_REFUSAL_CONTRADICTED
    assert fb_np.color_border != fb_con.color_border
    assert fb_np.color_bg != fb_con.color_bg

    # 4. Pedagogical explanations must distinguish lack of evidence vs contradiction
    assert "insufficient evidence" in fb_np.explanation.lower()
    assert "contradiction" in fb_con.explanation.lower()


def test_submit_verdict_accepted_marks_status():
    """Accepted verdict visibly updates character status in public state (§4.1)."""
    initial_state = make_test_public_state()
    engine = MockEngine(initial_state)
    app = GriductiveApp(engine=engine)

    assert "B2" in app.state.unsolved
    assert "B2" not in dict(app.state.proved)

    # Submit accepted verdict
    app.select_cell("B2")
    result = app.submit_verdict("B2", "innocent")

    assert result is not None
    assert result.verdict == "ACCEPTED"
    assert result.status == "innocent"

    # Public state updated
    assert ("B2", "innocent") in app.state.proved
    assert "B2" not in app.state.unsolved

    # Verdict panel feedback updated
    assert app.verdict_panel.last_feedback is not None
    assert app.verdict_panel.last_feedback.verdict == "ACCEPTED"
    assert "Emma (B2)" in app.verdict_panel.last_feedback.message

    # Renders frame without error
    app.render_frame()


def test_submit_verdict_not_provable_refusal():
    """Unjustified verdict is refused as NOT_PROVABLE without revealing clues or altering state."""
    initial_state = make_test_public_state()
    engine = MockEngine(initial_state)
    app = GriductiveApp(engine=engine)

    revealed_count_before = len(app.state.revealed)
    proved_count_before = len(app.state.proved)

    # Submit verdict for C2 (Frank) which cannot be proved yet
    app.select_cell("C2")
    result = app.submit_verdict("C2", "criminal")

    assert result is not None
    assert result.verdict == "NOT_PROVABLE"
    assert result.status is None

    # State must be completely unchanged (§4.1: no clue revealed, no status marked)
    assert len(app.state.revealed) == revealed_count_before
    assert len(app.state.proved) == proved_count_before
    assert "C2" in app.state.unsolved
    assert "C2" not in dict(app.state.proved)

    # Feedback displayed on screen
    assert app.verdict_panel.last_feedback is not None
    assert app.verdict_panel.last_feedback.verdict == "NOT_PROVABLE"
    assert "Frank (C2)" in app.verdict_panel.last_feedback.message

    app.render_frame()


def test_submit_verdict_contradicted_refusal():
    """Logically disproved verdict is refused as CONTRADICTED without altering state."""
    initial_state = make_test_public_state()
    engine = MockEngine(initial_state)
    app = GriductiveApp(engine=engine)

    revealed_count_before = len(app.state.revealed)
    proved_count_before = len(app.state.proved)

    # Submit verdict for B2 (Emma) as criminal when evidence forces innocent
    app.select_cell("B2")
    result = app.submit_verdict("B2", "criminal")

    assert result is not None
    assert result.verdict == "CONTRADICTED"
    assert result.status is None

    # State must be completely unchanged
    assert len(app.state.revealed) == revealed_count_before
    assert len(app.state.proved) == proved_count_before
    assert "B2" in app.state.unsolved
    assert "B2" not in dict(app.state.proved)

    # Feedback displayed on screen
    assert app.verdict_panel.last_feedback is not None
    assert app.verdict_panel.last_feedback.verdict == "CONTRADICTED"
    assert "Emma (B2)" in app.verdict_panel.last_feedback.message

    app.render_frame()


def test_button_hit_testing_and_shortcuts():
    """Tests mouse button click collision and keyboard shortcuts ('I' and 'C')."""
    panel = VerdictPanel(pygame.Rect(800, 240, 260, 470))
    panel.set_selected_cell("B2")

    # Click on innocent button
    click_inno = panel.btn_innocent_rect.center
    assert panel.handle_click(click_inno, is_unsolved=True) == "innocent"

    # Click on criminal button
    click_crim = panel.btn_criminal_rect.center
    assert panel.handle_click(click_crim, is_unsolved=True) == "criminal"

    # Click outside buttons
    outside_pos = (panel.bounds.x - 20, panel.bounds.y - 20)
    assert panel.handle_click(outside_pos, is_unsolved=True) is None

    # When card is already solved (is_unsolved=False), clicks must be ignored
    assert panel.handle_click(click_inno, is_unsolved=False) is None
    assert panel.handle_click(click_crim, is_unsolved=False) is None

    # Keyboard shortcuts 'I' and 'C'
    assert panel.handle_key(pygame.K_i, is_unsolved=True) == "innocent"
    assert panel.handle_key(pygame.K_c, is_unsolved=True) == "criminal"
    assert panel.handle_key(pygame.K_x, is_unsolved=True) is None

    # Keyboard shortcuts disabled when card is already solved
    assert panel.handle_key(pygame.K_i, is_unsolved=False) is None


def test_gui_boundary_b4_no_cnf_or_dpll():
    """Boundary 4: GUI must never import CNF encoder or DPLL solver."""
    import sys

    # Ensure verdict_panel and app are imported
    import griductive.gui.app  # noqa: F401
    import griductive.gui.verdict_panel  # noqa: F401

    loaded_modules = set(sys.modules.keys())

    # None of the logic submodules should be loaded by importing gui
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
