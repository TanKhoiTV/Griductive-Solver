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
    COLOR_BTN_CRIMINAL,
    COLOR_BTN_CRIMINAL_HOVER,
    COLOR_BTN_DISABLED,
    COLOR_BTN_INNOCENT,
    COLOR_BTN_INNOCENT_HOVER,
    COLOR_FOOTER_BG,
    COLOR_INK_DARK,
    COLOR_REFUSAL_CONTRADICTED,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_REFUSAL_NOT_PROVABLE_BG,
    COLOR_SURFACE_ELEVATED,
    COLOR_SURFACE_INSPECTOR,
    COLOR_VALUE_CHIP_BG,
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


def test_telemetry_split_rows_and_obsidian_inspector():
    """Obsidian inspector renders two-tone SOLVED/UNSOLVED/CLUES split-rows (DESIGN.md §5.3)."""
    state = make_test_public_state()
    app = GriductiveApp(state=state)

    assert tuple(app.telemetry_row_rects.keys()) == ("SOLVED", "UNSOLVED", "CLUES")
    prev_bottom = None
    for key in ("SOLVED", "UNSOLVED", "CLUES"):
        left_rect, right_rect = app.telemetry_row_rects[key]
        assert left_rect.height == 24
        assert right_rect.height == 24
        assert left_rect.right == right_rect.left
        assert left_rect.width > right_rect.width
        assert app.side_panel_rect.contains(left_rect)
        assert app.side_panel_rect.contains(right_rect)
        assert right_rect.bottom < app.verdict_panel.bounds.top
        if prev_bottom is not None:
            assert left_rect.top - prev_bottom == 4
        prev_bottom = left_rect.bottom

    app.render_frame()

    # Floating Obsidian Inspector container surface (#101218)
    assert app.screen.get_at((app.side_panel_rect.right - 4, app.side_panel_rect.bottom - 4))[
        :3
    ] == COLOR_SURFACE_INSPECTOR

    # Two-tone split rows: #1A1D25 dark label strip left | #B8BDC7 silver value chip right
    for key in ("SOLVED", "UNSOLVED", "CLUES"):
        left_rect, right_rect = app.telemetry_row_rects[key]
        assert app.screen.get_at((left_rect.left + 3, left_rect.top + 3))[:3] == (
            COLOR_SURFACE_ELEVATED
        )
        assert app.screen.get_at((right_rect.right - 3, right_rect.top + 3))[:3] == (
            COLOR_VALUE_CHIP_BG
        )


def test_dossier_inspector_render_states_and_truncation():
    """Dossier renders standby, unsolved, proved innocent/criminal, and long names cleanly."""
    pygame.init()
    try:
        surface = pygame.Surface((300, 520))
        panel = VerdictPanel(pygame.Rect(10, 10, 270, 496))

        cells = (
            CellInfo("A1", "Alice", "Doctor"),
            CellInfo("B1", "Bartholomew-Alexander", "Chief Cryptographer"),
            CellInfo("A2", "Charlie", "Merchant"),
            CellInfo("B2", "Diana", "Judge"),
        )
        state = PublicState(
            n=2,
            cells=cells,
            revealed=(
                RevealedCard("A1", "innocent", Clue(id="A1", kind="fact", region_cells=("A1",))),
                RevealedCard("A2", "criminal", Clue(id="A2", kind="fact", region_cells=("A2",))),
            ),
            proved=(("A1", "innocent"), ("A2", "criminal")),
            unsolved=("B1", "B2"),
        )

        for target in (None, "B1", "A1", "A2"):
            panel.set_selected_cell(target)
            panel.render(surface, state, mouse_pos=(0, 0))
    finally:
        pygame.quit()


def test_dual_verdict_buttons_rest_hover_and_disabled_inversion():
    """Dual [I] INNOCENT / [C] CRIMINAL bar supports tinted rest, hover inversion, and disabled."""
    pygame.init()
    try:
        surface = pygame.Surface((300, 520))
        panel = VerdictPanel(pygame.Rect(10, 10, 270, 496))
        state = make_test_public_state()

        # Adjacent geometry: 44px height, 4px horizontal gap
        assert panel.btn_innocent_rect.height == 44
        assert panel.btn_criminal_rect.height == 44
        assert panel.btn_criminal_rect.left - panel.btn_innocent_rect.right == 4

        inno_sample = (panel.btn_innocent_rect.left + 3, panel.btn_innocent_rect.top + 3)
        crim_sample = (panel.btn_criminal_rect.left + 3, panel.btn_criminal_rect.top + 3)

        # 1. Unsolved card rest state: dark semantic fills
        panel.set_selected_cell("B2")
        panel.render(surface, state, mouse_pos=(0, 0))
        assert surface.get_at(inno_sample)[:3] == COLOR_BTN_INNOCENT
        assert surface.get_at(crim_sample)[:3] == COLOR_BTN_CRIMINAL

        # 2. Hover on INNOCENT inverts fill to solid Signal Mint
        panel.render(surface, state, mouse_pos=panel.btn_innocent_rect.center)
        assert surface.get_at(inno_sample)[:3] == COLOR_BTN_INNOCENT_HOVER
        assert surface.get_at(crim_sample)[:3] == COLOR_BTN_CRIMINAL

        # 3. Hover on CRIMINAL inverts fill to solid Signal Crimson
        panel.render(surface, state, mouse_pos=panel.btn_criminal_rect.center)
        assert surface.get_at(inno_sample)[:3] == COLOR_BTN_INNOCENT
        assert surface.get_at(crim_sample)[:3] == COLOR_BTN_CRIMINAL_HOVER

        # 4. Proved card disables both buttons even when hovered
        panel.set_selected_cell("A1")
        panel.render(surface, state, mouse_pos=panel.btn_innocent_rect.center)
        assert surface.get_at(inno_sample)[:3] == COLOR_BTN_DISABLED
        assert surface.get_at(crim_sample)[:3] == COLOR_BTN_DISABLED
    finally:
        pygame.quit()


def test_structured_terminal_feedback_cards_and_amber_stripes():
    """Terminal card renders 22px colored header, #0D0E12 body, and amber diagonal stripes."""
    pygame.init()
    try:
        surface = pygame.Surface((300, 520))
        panel = VerdictPanel(pygame.Rect(10, 10, 270, 496))
        state = make_test_public_state()
        panel.set_selected_cell("B2")

        assert panel.feedback_header_rect.height == 22

        hdr_sample = (
            panel.feedback_header_rect.right - 4,
            panel.feedback_header_rect.centery,
        )
        body_sample = (
            panel.feedback_rect.right - 6,
            panel.feedback_rect.bottom - 30,
        )

        # 1. Idle placeholder
        panel.set_feedback(None)
        panel.render(surface, state, mouse_pos=(0, 0))
        assert surface.get_at(body_sample)[:3] == COLOR_FOOTER_BG

        # 2. ACCEPTED -> Signal Mint header + dark ink + #0D0E12 body
        fb_acc = VerdictFeedback("B2", "Emma", "innocent", "ACCEPTED")
        assert fb_acc.header_prefix == "[✓]"
        assert fb_acc.header_label == "[✓] VERDICT ACCEPTED"
        assert fb_acc.header_ink == COLOR_INK_DARK
        panel.set_feedback(fb_acc)
        panel.render(surface, state, mouse_pos=(0, 0))
        assert surface.get_at(hdr_sample)[:3] == COLOR_VERDICT_ACCEPTED
        assert surface.get_at(body_sample)[:3] == COLOR_FOOTER_BG

        # 3. NOT_PROVABLE -> Hazard Amber header + diagonal amber accent bar + #0D0E12 body
        fb_np = VerdictFeedback("C2", "Frank", "criminal", "NOT_PROVABLE")
        assert fb_np.header_prefix == "[!]"
        assert fb_np.header_label == "[!] REFUSAL: NOT PROVABLE"
        assert fb_np.header_ink == COLOR_INK_DARK
        panel.set_feedback(fb_np)
        panel.render(surface, state, mouse_pos=(0, 0))
        assert surface.get_at(body_sample)[:3] == COLOR_FOOTER_BG

        # Scan the 5px diagonal hazard stripe bar directly beneath the 22px header
        stripe_y = panel.feedback_header_rect.bottom + 2
        stripe_colors = {
            surface.get_at((x, stripe_y))[:3]
            for x in range(panel.feedback_rect.left + 4, panel.feedback_rect.right - 4)
        }
        assert COLOR_REFUSAL_NOT_PROVABLE in stripe_colors
        assert COLOR_REFUSAL_NOT_PROVABLE_BG in stripe_colors

        # 4. CONTRADICTED -> Signal Crimson header + #0D0E12 body
        fb_con = VerdictFeedback("B2", "Emma", "criminal", "CONTRADICTED")
        assert fb_con.header_prefix == "[✕]"
        assert fb_con.header_label == "[✕] REFUSAL: CONTRADICTED"
        panel.set_feedback(fb_con)
        panel.render(surface, state, mouse_pos=(0, 0))
        assert surface.get_at(hdr_sample)[:3] == COLOR_REFUSAL_CONTRADICTED
        assert surface.get_at(body_sample)[:3] == COLOR_FOOTER_BG
    finally:
        pygame.quit()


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
