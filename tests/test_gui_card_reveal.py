"""Unit tests for card flip and single reveal path (§4.1, Issue #48, ADR-009, Boundary 4)."""

from __future__ import annotations

import os

import pygame

from griductive.core.contracts import (
    Cell,
    CellInfo,
    Clue,
    DeductionStep,
    KbCounts,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.gui.app import GriductiveApp
from griductive.gui.board import BoardRenderer

# Headless video driver for automated testing
os.environ["SDL_VIDEODRIVER"] = "dummy"


def make_test_public_state() -> PublicState:
    """Creates a controlled 3x3 PublicState with one card revealed initially."""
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


class MockEngineWithRevealCheck:
    """Mock GameEngine tracking reveals and asserting single reveal path (ADR-009)."""

    def __init__(self, initial_state: PublicState) -> None:
        self.state = initial_state
        self.submitted_calls: list[tuple[Cell, Status]] = []
        self.reveal_clue_calls = 0

        # Engine's internal hidden clue repository
        self.hidden_clues: dict[Cell, Clue] = {
            "B2": Clue(id="B2", kind="different", region_cells=("A2", "C2")),
            "C2": Clue(id="C2", kind="fact", region_cells=("A3",), status="criminal"),
        }

    def public_state(self) -> PublicState:
        return self.state

    def reveal_clue(self, cell: Cell) -> None:
        """Helper that should NEVER be called directly by the GUI (ADR-009, Boundary 4)."""
        self.reveal_clue_calls += 1

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        """Atomically transitions status and performs single reveal on acceptance (ADR-009)."""
        self.submitted_calls.append((cell, status))

        if cell == "B2" and status == "innocent":
            # Accepted: atomically flip card, prove status and add clue to revealed
            clue = self.hidden_clues["B2"]
            new_proved = tuple(list(self.state.proved) + [(cell, status)])
            new_revealed = tuple(
                list(self.state.revealed) + [RevealedCard(cell=cell, status=status, clue=clue)]
            )
            new_unsolved = tuple(c for c in self.state.unsolved if c != cell)
            self.state = PublicState(
                n=self.state.n,
                cells=self.state.cells,
                revealed=new_revealed,
                proved=new_proved,
                unsolved=new_unsolved,
            )
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)

        if cell == "B2" and status == "criminal":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        return VerdictResult(cell=cell, verdict="NOT_PROVABLE")


def test_manual_play_accepted_verdict_single_reveal():
    """On an accepted verdict, flips card to reveal clue via single path (§4.1, Issue #48)."""
    initial_state = make_test_public_state()
    engine = MockEngineWithRevealCheck(initial_state)
    app = GriductiveApp(engine=engine)

    revealed_count_before = len(app.state.revealed)
    assert not BoardRenderer.is_cell_revealed("B2", app.state)

    # Submit accepted verdict for B2
    app.select_cell("B2")
    result = app.submit_verdict("B2", "innocent")

    assert result is not None
    assert result.verdict == "ACCEPTED"

    # 1. Exactly one reveal produced
    assert len(app.state.revealed) == revealed_count_before + 1

    # 2. GUI never called separate reveal_clue (Single reveal path, ADR-009, Boundary 4)
    assert engine.reveal_clue_calls == 0

    # 3. The revealed clue matches what the engine held for that cell
    revealed_clue = BoardRenderer.get_revealed_clue("B2", app.state)
    assert revealed_clue is not None
    assert revealed_clue == engine.hidden_clues["B2"]
    assert revealed_clue.kind == "different"
    assert revealed_clue.region_cells == ("A2", "C2")

    # 4. Card is marked revealed and flip animation triggered
    assert BoardRenderer.is_cell_revealed("B2", app.state)
    assert app.board_renderer.is_card_flipping("B2")

    # Renders cleanly
    app.render_frame()


def test_manual_play_rejected_verdict_zero_reveals():
    """Rejected verdict produces zero reveals and keeps card face-down (§4.1, Issue #48)."""
    initial_state = make_test_public_state()
    engine = MockEngineWithRevealCheck(initial_state)
    app = GriductiveApp(engine=engine)

    revealed_count_before = len(app.state.revealed)

    # NOT_PROVABLE
    result_np = app.submit_verdict("C2", "criminal")
    assert result_np is not None
    assert result_np.verdict == "NOT_PROVABLE"
    assert len(app.state.revealed) == revealed_count_before
    assert not BoardRenderer.is_cell_revealed("C2", app.state)
    assert not app.board_renderer.is_card_flipping("C2")

    # CONTRADICTED
    result_con = app.submit_verdict("B2", "criminal")
    assert result_con is not None
    assert result_con.verdict == "CONTRADICTED"
    assert len(app.state.revealed) == revealed_count_before
    assert not BoardRenderer.is_cell_revealed("B2", app.state)
    assert not app.board_renderer.is_card_flipping("B2")

    assert engine.reveal_clue_calls == 0


def test_auto_solve_step_single_reveal_and_flip():
    """Auto Solve step callback triggers exactly one card flip without duplicate reveals."""
    initial_state = make_test_public_state()
    engine = MockEngineWithRevealCheck(initial_state)
    app = GriductiveApp(engine=engine)

    clue_b2 = engine.hidden_clues["B2"]
    new_proved = tuple(list(app.state.proved) + [("B2", "innocent")])
    new_revealed = tuple(
        list(app.state.revealed) + [RevealedCard(cell="B2", status="innocent", clue=clue_b2)]
    )
    new_unsolved = tuple(c for c in app.state.unsolved if c != "B2")

    new_state = PublicState(
        n=app.state.n,
        cells=app.state.cells,
        revealed=new_revealed,
        proved=new_proved,
        unsolved=new_unsolved,
    )

    step = DeductionStep(
        step=1,
        active_clue_ids=("A1",),
        sat_queries=(),
        verdict=("B2", "innocent"),
        newly_revealed_clue=clue_b2,
        kb_counts=KbCounts(primary_vars=9, aux_vars=0, clause_count=12),
    )

    # Dispatch step to GUI
    app.on_auto_solve_step(step, new_state)

    # Exactly one new reveal
    assert len(app.state.revealed) == 2
    assert BoardRenderer.is_cell_revealed("B2", app.state)
    assert BoardRenderer.get_revealed_clue("B2", app.state) == clue_b2
    assert app.board_renderer.is_card_flipping("B2")
    assert engine.reveal_clue_calls == 0


def test_card_flip_animation_progression():
    """Verifies that card flip animation advances and completes (§4.1, Issue #48)."""
    renderer = BoardRenderer()
    renderer.calculate_layout(3)

    assert not renderer.is_card_flipping("B2")

    # Trigger flip animation
    renderer.trigger_card_flip("B2")
    assert renderer.is_card_flipping("B2")

    # Render during animation
    surface = pygame.Surface((1100, 760))
    state = make_test_public_state()
    renderer.render(surface, state)

    # Advance animations
    renderer.update_animations(step=0.5)
    assert renderer.is_card_flipping("B2")

    # Complete animation
    renderer.update_animations(step=0.6)
    assert not renderer.is_card_flipping("B2")

    # finish_animations clears all active flips
    renderer.trigger_card_flip("C2")
    renderer.finish_animations()
    assert not renderer.is_card_flipping("C2")


def test_no_duplicate_reveal_guarantee():
    """Ensures revealed cards set remains unique with no double reveal possible."""
    initial_state = make_test_public_state()
    engine = MockEngineWithRevealCheck(initial_state)
    app = GriductiveApp(engine=engine)

    # Submit accepted verdict for B2
    app.submit_verdict("B2", "innocent")
    revealed_cells = [rc.cell for rc in app.state.revealed]

    # No cell should ever be revealed twice
    assert len(revealed_cells) == len(set(revealed_cells))
    assert revealed_cells.count("B2") == 1


def test_gui_boundary_b4_no_cnf_or_dpll():
    """Boundary 4: GUI must never import CNF encoder or DPLL solver."""
    import sys

    # Ensure app and board are imported
    import griductive.gui.app  # noqa: F401
    import griductive.gui.board  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
