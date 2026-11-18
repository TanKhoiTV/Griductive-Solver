"""Phase 6 unit tests: modal overlays, keyboard navigation, multi-puzzle runtime, and 60 FPS QA."""

from __future__ import annotations

import os
import sys

import pygame
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"

import main as main_entry  # noqa: E402

from griductive.gui.app import GriductiveApp  # noqa: E402
from griductive.gui.fx import (  # noqa: E402
    HOVER_DURATION_S,
    MODAL_WIPE_DURATION_S,
    RETICLE_SNAP_DURATION_S,
)
from griductive.gui.overlays import (  # noqa: E402
    ModalOverlay,
    PuzzleOption,
    SolvedStats,
    format_duration,
)
from griductive.gui.theme import (  # noqa: E402
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_INVERT_BG,
    COLOR_REFUSAL_NOT_PROVABLE,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_INNOCENT,
    COLOR_STRIPE_ALT,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)


@pytest.fixture(autouse=True)
def ensure_pygame():
    """Ensures Pygame is initialised for each test and cleaned up safely."""
    if not pygame.get_init():
        pygame.init()
    yield


def _build_test_app() -> GriductiveApp:
    """Builds a GriductiveApp wired to the built-in 3x3 + 4x4 multi-puzzle runtime."""
    state, engine, agent, options = main_entry.build_runtime(step_delay_s=0.0)
    return GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
    )


def test_modal_overlay_wipe_animation_stripe_slide_and_hover():
    """Modal banner unfolds vertically in 180 ms with 16px stripe slide and 70 ms hover blend."""
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    overlay = ModalOverlay(viewport)
    stats = SolvedStats(
        board_size=3,
        total_cells=9,
        steps=8,
        elapsed_s=75.0,
        clues_revealed=9,
        mode="MANUAL",
    )
    assert format_duration(75.0) == "01:15"
    assert format_duration(0.0) == "00:00"

    overlay.open_solved(stats)
    assert overlay.is_open
    assert overlay.active_kind == "puzzle_solved"
    assert overlay.is_animating()
    assert overlay.wipe_progress == 0.0
    assert overlay.current_stripe_offset() == 16
    assert overlay.current_band_rect().height < overlay.band_rect.height

    # Halfway through the 180 ms wipe
    overlay.update_animations(
        dt=MODAL_WIPE_DURATION_S * 0.5,
        mouse_pos=overlay.btn_primary_rect.center,
    )
    assert 0.0 < overlay.wipe_progress < 1.0
    assert overlay.is_animating()
    assert 0 <= overlay.current_stripe_offset() < 16
    assert overlay.hover_progress("primary") > 0.0

    # Complete wipe + hover
    overlay.update_animations(dt=MODAL_WIPE_DURATION_S, mouse_pos=overlay.btn_primary_rect.center)
    assert overlay.wipe_progress == 1.0
    assert not overlay.is_animating()
    assert overlay.current_band_rect() == overlay.band_rect
    assert overlay.current_stripe_offset() == 0
    assert overlay.hover_progress("primary") == 1.0

    # Render onto headless surface and verify accent rail, primary hover, and right-wing stripes
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    overlay.render(surface, mouse_pos=overlay.btn_primary_rect.center)

    # Left 4px Signal Mint rail
    assert surface.get_at((2, overlay.band_rect.centery))[:3] == COLOR_STATUS_INNOCENT
    # Primary button hovered -> Acid Lime fill
    assert (
        surface.get_at((overlay.btn_primary_rect.left + 3, overlay.btn_primary_rect.top + 3))[:3]
        == COLOR_ACCENT_LIME
    )
    # Right wing contains diagonal matte stripes
    wing = overlay.stripe_wing_rect
    wing_pixels = {
        surface.get_at((x, wing.top + 10))[:3] for x in range(wing.left + 8, wing.left + 40)
    }
    assert COLOR_STRIPE_ALT in wing_pixels

    # Unhover primary over 70 ms -> returns to Stark White #ECEEF2
    overlay.update_animations(dt=HOVER_DURATION_S * 2.0, mouse_pos=(0, 0))
    overlay.render(surface, mouse_pos=(0, 0))
    assert (
        surface.get_at((overlay.btn_primary_rect.left + 3, overlay.btn_primary_rect.top + 3))[:3]
        == COLOR_INVERT_BG
    )


def test_all_four_overlay_kinds_render_distinct_accents():
    """Each modal overlay kind renders cleanly with its semantic left accent rail."""
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    overlay = ModalOverlay(viewport)
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))

    options = (
        PuzzleOption("p1", "SECTOR 01 // 3x3", 3, None, "BUILT-IN"),
        PuzzleOption("p2", "SECTOR 02 // 4x4", 4, None, "BUILT-IN"),
    )

    overlay.open_load_picker(options, active_puzzle_id="p1")
    overlay.finish_animations()
    overlay.render(surface)
    assert surface.get_at((2, overlay.band_rect.centery))[:3] == COLOR_ACCENT_CYAN

    overlay.open_confirm_restart()
    overlay.finish_animations()
    overlay.render(surface)
    assert surface.get_at((2, overlay.band_rect.centery))[:3] == COLOR_REFUSAL_NOT_PROVABLE

    overlay.open_confirm_exit()
    overlay.finish_animations()
    overlay.render(surface)
    assert surface.get_at((2, overlay.band_rect.centery))[:3] == COLOR_STATUS_CRIMINAL


def test_puzzle_solved_banner_manual_and_autosolve_triggers():
    """Completing a puzzle opens PUZZLE SOLVED banner with stats and LOAD NEXT / RESTART."""
    app = _build_test_app()
    assert app.state is not None
    assert app.state.n == 3

    # Advance deterministic session clock slightly before solving
    app.update_animations(dt=2.5)

    # Solve all 8 unsolved cells manually using true entailment hints from the loaded 3x3 puzzle
    while app.state.unsolved:
        forced = app.agent.hint(app.state)
        assert forced is not None
        cell, status = forced
        res = app.submit_verdict(cell, status)
        assert res is not None and res.verdict == "ACCEPTED"

    assert len(app.state.unsolved) == 0
    assert app.overlay.is_open
    assert app.overlay.active_kind == "puzzle_solved"
    assert app.overlay.solved_stats is not None
    assert app.overlay.solved_stats.board_size == 3
    assert app.overlay.solved_stats.steps == 8
    assert app.overlay.solved_stats.mode == "MANUAL"
    assert app.overlay.solved_stats.elapsed_s >= 2.5

    # Esc dismisses solved banner so player can inspect the board
    app.handle_key_event(pygame.K_ESCAPE)
    assert not app.overlay.is_open

    # Restart, then complete via Auto Solve stepping -> banner shows AUTO SOLVE
    app.restart()
    assert not app.overlay.is_open
    while app.step_auto_solve():
        pass

    assert len(app.state.unsolved) == 0
    assert app.overlay.is_open
    assert app.overlay.active_kind == "puzzle_solved"
    assert app.overlay.solved_stats is not None
    assert app.overlay.solved_stats.mode == "AUTO SOLVE"

    # Clicking LOAD NEXT cycles to the next archived puzzle cleanly
    app.overlay.finish_animations()
    app.handle_click_event(app.overlay.btn_primary_rect.center)
    assert not app.overlay.is_open
    assert app.active_puzzle_id == app.puzzle_options[1].puzzle_id


def test_load_picker_overlay_selection_and_4x4_full_chain():
    """LOAD [L] opens picker, switches between 3x3 and 4x4 JSON puzzles, and solves 4x4 chain."""
    app = _build_test_app()

    # Pressing L opens the Load Picker overlay with all JSON puzzles from core/puzzles/
    app.handle_key_event(pygame.K_l)
    assert app.overlay.is_open
    assert app.overlay.active_kind == "load_picker"
    assert len(app.overlay.options) >= 4
    assert app.overlay.selected_index == 0

    # Navigate to the 4x4 full-grammar puzzle (index 2: sector_gamma_4x4) and press Enter
    app.handle_key_event(pygame.K_DOWN)
    app.handle_key_event(pygame.K_DOWN)
    assert app.overlay.selected_index == 2
    app.handle_key_event(pygame.K_RETURN)

    assert not app.overlay.is_open
    assert app.state is not None
    assert app.state.n == 4
    assert app.active_puzzle_id == "sector_gamma_4x4"

    # Verify 4x4 puzzle exercises all 6 core clue kinds and returns all three verdict outcomes
    loaded_4x4 = app.puzzle_options[2].source
    clue_kinds = {clue.kind for clue in loaded_4x4.hidden_clues.values()}
    assert {"fact", "same", "different", "exactly", "at_least", "at_most"}.issubset(clue_kinds)

    # Speculative guess on D4 before prerequisites are revealed -> NOT_PROVABLE
    refusal_np = app.submit_verdict("D4", "innocent")
    assert refusal_np is not None and refusal_np.verdict == "NOT_PROVABLE"

    # Opposite verdict on forced cell B2 -> CONTRADICTED
    refusal_con = app.submit_verdict("B2", "criminal")
    assert refusal_con is not None and refusal_con.verdict == "CONTRADICTED"

    # Full 15-step forced deduction solves the 4x4 puzzle and opens PUZZLE SOLVED
    while app.state.unsolved:
        forced = app.agent.hint(app.state)
        assert forced is not None
        cell, status = forced
        res = app.submit_verdict(cell, status)
        assert res is not None and res.verdict == "ACCEPTED"

    assert len(app.state.unsolved) == 0
    assert app.overlay.active_kind == "puzzle_solved"
    assert app.overlay.solved_stats is not None
    assert app.overlay.solved_stats.board_size == 4
    assert app.overlay.solved_stats.steps == 15

    # Re-open Load Picker via click on LOAD button, click row 0 twice to switch back to 3x3
    app.handle_key_event(pygame.K_ESCAPE)
    app.handle_click_event(app.controls_bar.btn_load_rect.center)
    assert app.overlay.active_kind == "load_picker"
    app.overlay.finish_animations()
    # Row 2 (sector_gamma_4x4) is currently selected; clicking row 0 selects it, second click loads
    row0_center = app.overlay.option_rects[0].center
    app.handle_click_event(row0_center)
    assert app.overlay.is_open
    assert app.overlay.selected_index == 0
    app.handle_click_event(row0_center)
    assert not app.overlay.is_open
    assert app.state.n == 3
    assert app.active_puzzle_id == "sector_alpha_3x3"


def test_confirm_exit_and_confirm_restart_overlays_and_input_isolation():
    """Esc opens pause menu; confirm_exit & confirm_restart guard actions & isolate input."""
    app = _build_test_app()
    app.is_running = True

    # 1. Esc during gameplay opens Pause Menu (Continue resumes via Esc)
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.active_kind == "pause_menu"
    assert app.is_running is True

    # Board click while overlay is open does NOT select a cell underneath
    app.board_renderer.calculate_layout(3)
    b2_rect = app.board_renderer.get_cell_rect("B2")
    assert b2_rect is not None
    # Click inside band (not on buttons) keeps overlay open and does not select B2
    app.handle_click_event((app.overlay.band_rect.centerx, app.overlay.band_rect.top + 10))
    assert app.selected_cell is None

    # Esc resumes from Pause Menu
    app.handle_key_event(pygame.K_ESCAPE)
    assert not app.overlay.is_open
    assert app.is_running is True

    # Confirm Exit overlay -> Esc cancels, Enter exits
    app.open_confirm_exit()
    assert app.overlay.active_kind == "confirm_exit"
    app.handle_key_event(pygame.K_ESCAPE)
    assert not app.overlay.is_open
    assert app.is_running is True

    app.open_confirm_exit()
    app.handle_key_event(pygame.K_RETURN)
    assert not app.overlay.is_open
    assert app.is_running is False

    # 2. Restart with zero progress restarts immediately without modal guard
    app.handle_key_event(pygame.K_r)
    assert not app.overlay.is_open

    # Make progress (prove B2) -> R now opens Confirm Restart guard
    app.submit_verdict("B2", "innocent")
    assert len(app.state.proved) == 2
    app.handle_key_event(pygame.K_r)
    assert app.overlay.active_kind == "confirm_restart"

    # Cancel preserves progress
    app.handle_key_event(pygame.K_n)
    assert not app.overlay.is_open
    assert len(app.state.proved) == 2

    # Confirm resets board cleanly
    app.handle_key_event(pygame.K_r)
    app.handle_key_event(pygame.K_RETURN)
    assert not app.overlay.is_open
    assert len(app.state.proved) == 1
    assert "B2" in app.state.unsolved


def test_arrow_and_wasd_navigation_synced_with_animated_reticle():
    """Arrow keys and WASD (Shift+A for left) move selection and trigger 120 ms reticle snap."""
    app = _build_test_app()
    assert app.selected_cell is None

    # First navigation key selects A1 and renders initial locked reticle
    app.handle_key_event(pygame.K_RIGHT)
    assert app.selected_cell == "A1"
    app.render_frame(dt=1.0 / 60.0)
    assert not app.board_renderer.is_reticle_snapping()

    # Right arrow -> B1 triggers 120 ms reticle lock-on snap
    app.handle_key_event(pygame.K_RIGHT)
    assert app.selected_cell == "B1"
    app.render_frame(dt=0.0)  # Sync reticle without advancing full duration
    assert app.board_renderer.is_reticle_snapping()

    # Advancing full snap duration locks reticle cleanly onto B1
    app.update_animations(dt=RETICLE_SNAP_DURATION_S)
    assert not app.board_renderer.is_reticle_snapping()

    # Down (S), Right (D), Up (W), Shift+A (left)
    app.handle_key_event(pygame.K_s)
    assert app.selected_cell == "B2"
    app.handle_key_event(pygame.K_d)
    assert app.selected_cell == "C2"
    app.handle_key_event(pygame.K_w)
    assert app.selected_cell == "C1"
    app.handle_key_event(pygame.K_a, mod=pygame.KMOD_SHIFT)
    assert app.selected_cell == "B1"

    # Clamping at edges (left from A1 stays A1; up from A1 stays A1)
    app.handle_key_event(pygame.K_LEFT)
    assert app.selected_cell == "A1"
    app.handle_key_event(pygame.K_LEFT)
    assert app.selected_cell == "A1"
    app.handle_key_event(pygame.K_UP)
    assert app.selected_cell == "A1"

    # Bare K_a (no Shift) remains AUTO SOLVE [A], not left navigation
    app.select_cell("B2")
    app.agent = None  # Keep deterministic without spawning worker thread
    app.handle_key_event(pygame.K_a, mod=0)
    assert app.selected_cell == "B2"
    assert app.is_auto_solving is True
    app.stop_auto_solve()


def test_60fps_headless_smoke_and_boundary_b4_isolation():
    """Runs multi-frame 60 FPS headless smoke loops across overlays and verifies Boundary 4."""
    app = _build_test_app()
    app.select_cell("A1")
    app.open_load_picker()
    # Run 20 frames through the real Pygame loop with active modal wipe animation
    app.run(max_frames=20)
    assert app.overlay.wipe_progress == 1.0

    # Boundary 4: overlays & app must never import CNF encoder or DPLL solver
    import griductive.gui.app  # noqa: F401
    import griductive.gui.overlays  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
