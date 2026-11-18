"""Deterministic unit tests for Phase 5 60 FPS mechanical-optical animations (DESIGN.md §6)."""

from __future__ import annotations

import os
import sys

import pygame
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"

from griductive.core.contracts import (  # noqa: E402
    Cell,
    CellInfo,
    Clue,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.gui.app import GriductiveApp  # noqa: E402
from griductive.gui.board import BoardRenderer  # noqa: E402
from griductive.gui.controls import ControlsBar  # noqa: E402
from griductive.gui.fx import (  # noqa: E402
    AUTO_SOLVE_TICK_S,
    CLUE_BREATHE_PERIOD_S,
    CLUE_SCAN_DURATION_S,
    FLIP_DURATION_S,
    HOVER_DURATION_S,
    PROOF_PULSE_DURATION_S,
    REFUSAL_CARD_FLASH_DURATION_S,
    REFUSAL_CONTRADICTED_DURATION_S,
    REFUSAL_NOT_PROVABLE_DURATION_S,
    RETICLE_SNAP_DURATION_S,
    amber_pulse_alpha,
    breathing_alpha,
    damped_shake_offset,
    ease_in_out_cubic,
    ease_out_cubic,
    ease_out_expo,
    flip_scale,
    is_flip_flash_frame,
    lerp,
    lerp_color,
    lerp_rect,
    quantized_step,
    step_towards,
    sub_progress,
)
from griductive.gui.theme import (  # noqa: E402
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_CYAN_BG,
    COLOR_ACCENT_LIME,
    COLOR_BTN_INNOCENT,
    COLOR_BTN_INNOCENT_HOVER,
    COLOR_RETICLE,
    HEADER_HEIGHT,
    WINDOW_WIDTH,
)
from griductive.gui.verdict_panel import VerdictFeedback, VerdictPanel  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    """Initialises Pygame once for headless animation rendering checks."""
    pygame.init()
    yield
    pygame.quit()


def make_3x3_state() -> PublicState:
    """Creates a clean 3x3 PublicState with A1 revealed."""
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


class MockVerdictEngine:
    """Minimal mock engine emitting ACCEPTED, NOT_PROVABLE, and CONTRADICTED results."""

    def __init__(self, state: PublicState) -> None:
        self.initial_state = state
        self.state = state

    def public_state(self) -> PublicState:
        return self.state

    def restart(self) -> None:
        self.state = self.initial_state

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        if cell == "B2" and status == "innocent":
            clue = Clue(id="B2", kind="fact", region_cells=("C2",), status="criminal")
            self.state = PublicState(
                n=self.state.n,
                cells=self.state.cells,
                revealed=self.state.revealed + (RevealedCard("B2", "innocent", clue),),
                proved=self.state.proved + (("B2", "innocent"),),
                unsolved=tuple(c for c in self.state.unsolved if c != "B2"),
            )
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)
        if cell == "B2" and status == "criminal":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")
        return VerdictResult(cell=cell, verdict="NOT_PROVABLE")


def test_fx_easing_curves_and_quantization():
    """Verifies ease_out_expo, ease_out_cubic, quantized_step, and interpolation helpers."""
    # ease_out_expo: crisp lock-on with zero overshoot
    assert ease_out_expo(-0.5) == 0.0
    assert ease_out_expo(0.0) == 0.0
    assert ease_out_expo(1.0) == 1.0
    assert ease_out_expo(1.5) == 1.0
    assert 0.70 < ease_out_expo(0.2) < 0.80
    assert ease_out_expo(0.1) < ease_out_expo(0.3) < ease_out_expo(0.7) < 1.0

    # ease_out_cubic: smooth deceleration without bounce
    assert ease_out_cubic(-1.0) == 0.0
    assert ease_out_cubic(0.0) == 0.0
    assert ease_out_cubic(0.5) == pytest.approx(0.875)
    assert ease_out_cubic(1.0) == 1.0
    assert ease_out_cubic(2.0) == 1.0

    # ease_in_out_cubic: smooth departure from rest and clean exit without bounce
    assert ease_in_out_cubic(-1.0) == 0.0
    assert ease_in_out_cubic(0.0) == 0.0
    assert ease_in_out_cubic(0.25) == pytest.approx(0.0625)
    assert ease_in_out_cubic(0.5) == pytest.approx(0.5)
    assert ease_in_out_cubic(0.75) == pytest.approx(0.9375)
    assert ease_in_out_cubic(1.0) == 1.0
    assert ease_in_out_cubic(2.0) == 1.0

    # quantized_step: discrete industrial levels
    assert quantized_step(0.0, 4) == 0.0
    assert quantized_step(0.24, 4) == 0.0
    assert quantized_step(0.25, 4) == 0.25
    assert quantized_step(0.51, 4) == 0.5
    assert quantized_step(0.99, 4) == 0.75
    assert quantized_step(1.0, 4) == 1.0

    # Linear / color / rect / step helpers
    assert lerp(6.0, 2.0, 0.5) == pytest.approx(4.0)
    assert lerp_color((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
    r = lerp_rect(pygame.Rect(0, 0, 100, 100), pygame.Rect(100, 200, 120, 140), 0.5)
    assert r == pygame.Rect(50, 100, 110, 120)
    assert step_towards(0.0, 1.0, 0.25) == pytest.approx(0.25)
    assert step_towards(0.9, 1.0, 0.25) == pytest.approx(1.0)
    assert step_towards(0.5, 0.0, 0.2) == pytest.approx(0.3)

    # Staggered sub-window mapping
    assert sub_progress(0.1, 0.2, 0.6) == 0.0
    assert sub_progress(0.4, 0.2, 0.6) == pytest.approx(0.5)
    assert sub_progress(0.8, 0.2, 0.6) == 1.0
    assert sub_progress(0.5, 0.5, 0.5) == 1.0


def test_fx_flip_shake_and_pulse_math():
    """Verifies flip_scale, midpoint flash window, damped shake, amber pulse, and breathing."""
    assert flip_scale(0.0) == pytest.approx(1.0)
    assert flip_scale(0.5) == pytest.approx(0.0)
    assert flip_scale(1.0) == pytest.approx(1.0)
    assert flip_scale(0.75) == pytest.approx(ease_out_cubic(0.5))

    assert is_flip_flash_frame(0.5) is True
    assert is_flip_flash_frame(0.46) is True
    assert is_flip_flash_frame(0.0) is False
    assert is_flip_flash_frame(1.0) is False

    # CONTRADICTED damped shake: 0 at boundaries, oscillating & decaying in between
    assert damped_shake_offset(0.0) == 0
    assert damped_shake_offset(1.0) == 0
    early = damped_shake_offset(1.0 / 12.0)  # sin(pi/2) = +1
    late = damped_shake_offset(9.0 / 12.0)  # sin(4.5*pi) = +1 with smaller envelope
    assert early > 0
    assert abs(early) > abs(late)

    # NOT_PROVABLE amber pulse: 255 -> 140 -> 255
    assert amber_pulse_alpha(0.0) == 255
    assert amber_pulse_alpha(0.5) == 140
    assert amber_pulse_alpha(1.0) == 255

    # Clue breathing loop: starts at peak 255, trough 185 at half period
    assert breathing_alpha(0.0) == 255
    assert breathing_alpha(CLUE_BREATHE_PERIOD_S / 2.0) == 185
    assert breathing_alpha(CLUE_BREATHE_PERIOD_S) == 255


def test_board_card_flip_flash_seam_and_proof_pulse():
    """Card flip renders 3px white/Acid Lime midpoint seam and synchronized 200 ms proof pulse."""
    renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
    state = make_3x3_state()
    surface = pygame.Surface((1100, 760))
    renderer.calculate_layout(3)

    renderer.trigger_card_flip("B2")
    assert renderer.is_card_flipping("B2")
    assert renderer.is_proof_pulsing("B2")

    # Advance precisely to midpoint t = 0.5 (130 ms)
    renderer.update_animations(dt=FLIP_DURATION_S * 0.5)
    assert renderer.is_card_flipping("B2")
    assert renderer.is_proof_pulsing("B2")  # 130 ms < 200 ms

    # Render without advancing to inspect exact midpoint optical flash seam
    renderer.render(surface, state, advance_animations=False)
    b2_rect = renderer.get_cell_rect("B2")
    assert b2_rect is not None
    # Centerline 1px stark white core flanked by Acid Lime seam
    assert surface.get_at((b2_rect.centerx, b2_rect.top - 1))[:3] == COLOR_RETICLE
    assert surface.get_at((b2_rect.centerx - 1, b2_rect.top - 1))[:3] == COLOR_ACCENT_LIME
    assert surface.get_at((b2_rect.centerx + 1, b2_rect.top - 1))[:3] == COLOR_ACCENT_LIME

    # After 200 ms total, proof pulse completes while 260 ms flip is still running
    renderer.update_animations(dt=PROOF_PULSE_DURATION_S - FLIP_DURATION_S * 0.5 + 0.005)
    assert not renderer.is_proof_pulsing("B2")
    assert renderer.is_card_flipping("B2")

    # After 260 ms total, flip finishes cleanly
    renderer.update_animations(dt=FLIP_DURATION_S)
    assert not renderer.is_card_flipping("B2")


def test_board_reticle_lock_on_snap_interpolation_and_contraction():
    """Reticle locks immediately on initial pick, then snaps over 120 ms with +6px -> +2px pad."""
    renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
    state = make_3x3_state()
    surface = pygame.Surface((1100, 760))

    # First selection locks immediately onto A1 at +2px padding
    renderer.render(surface, state, selected_cell="A1", advance_animations=False)
    a1_rect = renderer.get_cell_rect("A1")
    c3_rect = renderer.get_cell_rect("C3")
    assert a1_rect is not None and c3_rect is not None
    rect0, pad0, prog0 = renderer.get_reticle_state()
    assert rect0 == a1_rect
    assert pad0 == 2
    assert prog0 == pytest.approx(1.0)
    assert not renderer.is_reticle_snapping()

    # Switch selection to C3 -> starts 120 ms snap from A1 with +6px overshoot padding
    renderer.render(surface, state, selected_cell="C3", advance_animations=False)
    assert renderer.is_reticle_snapping()
    rect_start, pad_start, prog_start = renderer.get_reticle_state()
    assert rect_start == a1_rect
    assert pad_start == 6
    assert prog_start == pytest.approx(0.0)

    # Halfway through 120 ms snap (60 ms): reticle moved sharply toward C3 & padding contracted
    renderer.update_animations(dt=RETICLE_SNAP_DURATION_S * 0.5)
    rect_mid, pad_mid, prog_mid = renderer.get_reticle_state()
    assert rect_mid is not None
    assert a1_rect.x < rect_mid.x <= c3_rect.x
    assert a1_rect.y < rect_mid.y <= c3_rect.y
    assert 2 <= pad_mid < 6
    assert prog_mid == pytest.approx(0.5)

    # Complete snap at >= 120 ms
    renderer.update_animations(dt=RETICLE_SNAP_DURATION_S * 0.6)
    rect_end, pad_end, prog_end = renderer.get_reticle_state()
    assert rect_end == c3_rect
    assert pad_end == 2
    assert prog_end == pytest.approx(1.0)
    assert not renderer.is_reticle_snapping()


def test_board_clue_region_scan_in_and_breathing_loop():
    """Clue highlight runs a 160 ms cyan scan-in then breathes border alpha (185..255)."""
    renderer = BoardRenderer(pygame.Rect(40, 88, 740, 628))
    state = make_3x3_state()
    surface = pygame.Surface((1100, 760))

    # First render with A1 clue region {"A1", "B2"} starts scan-in at 0.0
    renderer.render(
        surface,
        state,
        highlight_cells={"A1", "B2"},
        selected_cell="A1",
        clue_source_cell="A1",
        advance_animations=False,
    )
    assert renderer.is_clue_scanning()
    assert renderer.clue_scan_progress == pytest.approx(0.0)

    # Advance halfway through 160 ms scan-in and render scanline cleanly
    renderer.update_animations(dt=CLUE_SCAN_DURATION_S * 0.5)
    assert renderer.is_clue_scanning()
    assert renderer.clue_scan_progress == pytest.approx(0.5)
    renderer.render(
        surface,
        state,
        highlight_cells={"A1", "B2"},
        selected_cell="A1",
        clue_source_cell="A1",
        advance_animations=False,
    )

    # Finish scan-in -> enters 1.8 s idle breathing loop starting at alpha 255
    renderer.update_animations(dt=CLUE_SCAN_DURATION_S * 0.5)
    assert not renderer.is_clue_scanning()
    assert renderer.clue_border_alpha() == 255

    # Advance half breathing period (0.9 s) -> reaches trough alpha 185
    renderer.update_animations(dt=CLUE_BREATHE_PERIOD_S * 0.5)
    assert renderer.clue_border_alpha() == 185
    renderer.render(
        surface,
        state,
        highlight_cells={"A1", "B2"},
        selected_cell="A1",
        clue_source_cell="A1",
        advance_animations=False,
    )


def test_refusal_micro_feedback_not_provable_vs_contradicted():
    """NOT_PROVABLE pulses amber with zero shake; CONTRADICTED shakes panel & flashes card."""
    state = make_3x3_state()
    engine = MockVerdictEngine(state)
    app = GriductiveApp(engine=engine)
    app.select_cell("C2")

    # 1. NOT_PROVABLE -> amber border pulse (220 ms) + zero horizontal shake
    res_np = app.submit_verdict("C2", "criminal")
    assert res_np is not None and res_np.verdict == "NOT_PROVABLE"
    assert app.verdict_panel.is_feedback_animating()
    assert app.board_renderer.is_cell_refusal_animating("C2")
    assert app.verdict_panel.feedback_shake_offset() == 0

    app.verdict_panel.update_animations(dt=REFUSAL_NOT_PROVABLE_DURATION_S * 0.5)
    assert app.verdict_panel.feedback_shake_offset() == 0
    assert app.verdict_panel.feedback_border_alpha() == 140
    app.render_frame(dt=0.0)

    app.verdict_panel.update_animations(dt=REFUSAL_NOT_PROVABLE_DURATION_S)
    assert not app.verdict_panel.is_feedback_animating()
    assert app.verdict_panel.feedback_border_alpha() == 255

    # 2. CONTRADICTED -> damped horizontal micro-shake (240 ms) + crimson card flash (140 ms)
    app.select_cell("B2")
    res_con = app.submit_verdict("B2", "criminal")
    assert res_con is not None and res_con.verdict == "CONTRADICTED"
    assert app.verdict_panel.is_feedback_animating()
    assert app.board_renderer.is_cell_refusal_animating("B2")
    assert app.verdict_panel.feedback_shake_offset() == 0  # t = 0.0

    # Early shake frame produces non-zero horizontal offset
    app.verdict_panel.update_animations(dt=REFUSAL_CONTRADICTED_DURATION_S / 12.0)
    assert app.verdict_panel.feedback_shake_offset() != 0
    app.render_frame(dt=0.0)

    # Card crimson flash expires after 140 ms; panel shake completes after 240 ms
    app.board_renderer.update_animations(dt=REFUSAL_CARD_FLASH_DURATION_S + 0.005)
    assert not app.board_renderer.is_cell_refusal_animating("B2")
    app.verdict_panel.update_animations(dt=REFUSAL_CONTRADICTED_DURATION_S)
    assert not app.verdict_panel.is_feedback_animating()
    assert app.verdict_panel.feedback_shake_offset() == 0


def test_controls_bar_pixel_matrix_clock_and_crisp_hover_transitions():
    """ControlsBar advances pixel-matrix on a 120 ms clock and transitions hover over 70 ms."""
    bar = ControlsBar(pygame.Rect(0, 0, WINDOW_WIDTH, HEADER_HEIGHT))
    surface = pygame.Surface((WINDOW_WIDTH, HEADER_HEIGHT))

    # Quantized 120 ms Auto Solve pixel-matrix clock
    assert bar.loader_phase == 0
    bar.update_animations(dt=AUTO_SOLVE_TICK_S * 0.9, is_solving=True)
    assert bar.loader_phase == 0
    bar.update_animations(dt=AUTO_SOLVE_TICK_S * 0.2, is_solving=True)
    assert bar.loader_phase == 1
    bar.update_animations(dt=AUTO_SOLVE_TICK_S * 2.0, is_solving=True)
    assert bar.loader_phase == 3
    bar.render(surface, mouse_pos=(0, 0), is_solving=True)

    # Stopping Auto Solve resets loader phase to 0
    bar.update_animations(dt=0.016, is_solving=False)
    assert bar.loader_phase == 0

    # Crisp 70 ms hover transition on HINT [H] button
    hint_center = bar.btn_hint_rect.center
    sample_pt = (bar.btn_hint_rect.left + 4, bar.btn_hint_rect.top + 4)

    bar.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=hint_center, is_solving=False)
    assert bar.hover_progress("hint") == pytest.approx(0.5)
    bar.render(surface, mouse_pos=hint_center, is_solving=False)
    mid_color = surface.get_at(sample_pt)[:3]
    assert mid_color != COLOR_ACCENT_CYAN_BG
    assert mid_color != COLOR_ACCENT_CYAN

    bar.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=hint_center, is_solving=False)
    assert bar.hover_progress("hint") == pytest.approx(1.0)
    bar.render(surface, mouse_pos=hint_center, is_solving=False)
    assert surface.get_at(sample_pt)[:3] == COLOR_ACCENT_CYAN


def test_verdict_panel_crisp_hover_transition_and_app_restart_clears_all_fx():
    """VerdictPanel transitions hover over 70 ms, and app.restart() clears all active animations."""
    panel = VerdictPanel(pygame.Rect(10, 10, 270, 496))
    surface = pygame.Surface((300, 520))
    state = make_3x3_state()
    panel.set_selected_cell("B2")

    inno_center = panel.btn_innocent_rect.center
    sample_pt = (panel.btn_innocent_rect.left + 3, panel.btn_innocent_rect.top + 3)

    panel.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=inno_center, can_submit=True)
    assert panel.hover_progress("innocent") == pytest.approx(0.5)
    panel.render(surface, state, mouse_pos=inno_center)
    mid_color = surface.get_at(sample_pt)[:3]
    assert mid_color != COLOR_BTN_INNOCENT
    assert mid_color != COLOR_BTN_INNOCENT_HOVER

    panel.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=inno_center, can_submit=True)
    assert panel.hover_progress("innocent") == pytest.approx(1.0)
    panel.render(surface, state, mouse_pos=inno_center)
    assert surface.get_at(sample_pt)[:3] == COLOR_BTN_INNOCENT_HOVER

    # Full app animation reset on restart()
    engine = MockVerdictEngine(state)
    app = GriductiveApp(engine=engine)
    app.select_cell("B2")
    app.submit_verdict("B2", "criminal")
    app.board_renderer.trigger_card_flip("C2")
    app.controls_bar.update_animations(dt=0.25, is_solving=True)
    assert app.verdict_panel.is_feedback_animating()
    assert app.board_renderer.is_card_flipping("C2")
    assert app.board_renderer.is_proof_pulsing("C2")
    assert app.controls_bar.loader_phase >= 2

    app.restart()
    assert not app.verdict_panel.is_feedback_animating()
    assert not app.board_renderer.is_card_flipping("C2")
    assert not app.board_renderer.is_proof_pulsing("C2")
    assert not app.board_renderer.is_cell_refusal_animating("B2")
    assert app.controls_bar.loader_phase == 0

    # Verify ACCEPTED feedback does not trigger shake
    panel.set_feedback(VerdictFeedback("B2", "Emma", "innocent", "ACCEPTED"))
    assert not panel.is_feedback_animating()
    assert panel.feedback_shake_offset() == 0


def test_fx_boundary_b4_no_logic_import():
    """Boundary 4: fx animation helpers must never import griductive.logic."""
    import griductive.gui.fx  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
