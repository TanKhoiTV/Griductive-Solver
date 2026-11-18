"""Unit tests for JSON puzzles, PuzzleSelectorMenu, SceneTransition, and Pause Menu."""

from __future__ import annotations

import json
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
from griductive.gui.puzzle_selector import PuzzleSelectorMenu  # noqa: E402
from griductive.gui.theme import (  # noqa: E402
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_LIME,
    COLOR_BG,
    COLOR_STRIPE_ALT,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from griductive.gui.transitions import (  # noqa: E402
    DEFAULT_TRANSITION_CONFIG,
    TRANSITION_RENDERERS,
    SceneTransition,
    TransitionConfig,
)


@pytest.fixture(autouse=True)
def ensure_pygame():
    """Ensures Pygame is initialised for each test."""
    if not pygame.get_init():
        pygame.init()
    yield


def _build_app(
    *,
    show_start_menu: bool = True,
    transition_config: TransitionConfig | None = None,
) -> GriductiveApp:
    state, engine, agent, options = main_entry.build_runtime(step_delay_s=0.0)
    return GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=show_start_menu,
        transition_config=transition_config,
    )


def test_puzzles_loaded_from_directory_and_no_hardcoded_puzzles_in_main():
    """All puzzles live in Source/griductive/core/puzzles/ as valid ADR-003 JSON files."""
    assert not hasattr(main_entry, "build_demo_puzzle")
    assert not hasattr(main_entry, "build_demo_3x3_spec")
    assert not hasattr(main_entry, "build_demo_4x4_spec")

    files = main_entry.discover_puzzle_files()
    assert len(files) >= 4

    for path in files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        # Pure ADR-003 schema: no derived/cached deduction_order or prerequisites fields
        assert set(raw.keys()) == {"id", "name", "n", "face_up", "cells"}
        loaded = main_entry.load_puzzle_file(path)

        # Hidden solution satisfies every clue and solves 100% with zero guesses
        truth = {cid: (st == "criminal") for cid, st in loaded.hidden_statuses.items()}
        for clue in loaded.hidden_clues.values():
            assert main_entry._clue_consistent(clue, truth)

        engine = main_entry.DemoEngine.from_loaded_puzzle(loaded)
        agent = main_entry.DemoAgent(engine, step_delay_s=0.0)
        while engine.public_state().unsolved:
            step_res = agent.step(engine.public_state())
            assert step_res is not None, f"{loaded.puzzle_id} stalled without a forced move"
        assert dict(engine.public_state().proved) == loaded.hidden_statuses


def test_puzzle_selector_layout_navigation_animations_and_render():
    """PuzzleSelectorMenu supports browsing, 120 ms reticle snap, click/double-click, and render."""
    _, _, _, options = main_entry.build_runtime(step_delay_s=0.0)
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    selector = PuzzleSelectorMenu(viewport, options=options, active_puzzle_id=options[0].puzzle_id)

    assert len(selector.options) == len(options)
    assert selector.selected_index == 0
    assert len(selector.row_rects) == min(5, len(options))
    assert viewport.contains(selector.btn_deploy_rect)
    assert viewport.contains(selector.btn_back_rect)
    assert not selector.btn_deploy_rect.colliderect(selector.btn_back_rect)

    # 180 ms intro wipe & 16px stripe slide
    assert selector.intro_progress == 0.0
    assert selector.current_stripe_offset() == 16
    selector.update_animations(dt=MODAL_WIPE_DURATION_S, mouse_pos=(0, 0))
    assert selector.intro_progress == 1.0
    assert selector.current_stripe_offset() == 0

    # Keyboard down triggers 120 ms reticle snap to row 1
    assert selector.handle_key(pygame.K_DOWN) == "select_option"
    assert selector.selected_index == 1
    assert selector.is_reticle_snapping()
    selector.update_animations(dt=RETICLE_SNAP_DURATION_S, mouse_pos=(0, 0))
    assert not selector.is_reticle_snapping()

    # Click row 2 once -> selects it; click row 2 again -> deploys it
    row2_center = selector.row_rects[2].center
    assert selector.handle_click(row2_center) == "select_option"
    assert selector.selected_index == 2
    assert selector.handle_click(row2_center) == "deploy"

    # DEPLOY and BACK clicks & Esc key
    assert selector.handle_click(selector.btn_deploy_rect.center) == "deploy"
    assert selector.handle_click(selector.btn_back_rect.center) == "back"
    assert selector.handle_key(pygame.K_ESCAPE) == "back"
    assert selector.handle_key(pygame.K_RETURN) == "deploy"

    # Hover blend on DEPLOY over 70 ms
    selector.update_animations(dt=HOVER_DURATION_S, mouse_pos=selector.btn_deploy_rect.center)
    assert selector.hover_progress("deploy") == 1.0

    # Render onto headless surface and verify Acid Lime DEPLOY & right-wing stripes
    selector.finish_animations()
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    selector.render(surface, mouse_pos=(0, 0))
    assert (
        surface.get_at((selector.btn_deploy_rect.left + 8, selector.btn_deploy_rect.top + 8))[:3]
        == COLOR_ACCENT_LIME
    )
    wing = selector.right_wing_rect
    wing_pixels = {
        surface.get_at((x, wing.top + 14))[:3] for x in range(wing.left + 8, wing.left + 44)
    }
    assert COLOR_STRIPE_ALT in wing_pixels


@pytest.mark.parametrize("style", ("shutter_wipe", "fade", "slide_left", "scanline_wipe", "none"))
def test_scene_transition_all_pluggable_styles(style):
    """Every registered transition style executes midpoint once and renders cleanly."""
    assert style in TRANSITION_RENDERERS
    cfg = TransitionConfig(style=style, duration_s=0.20, accent_color=COLOR_ACCENT_CYAN)
    transition = SceneTransition(cfg)

    old_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    old_surf.fill((20, 30, 40))
    live_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    live_surf.fill(COLOR_BG)

    midpoint_calls = 0

    def _on_mid() -> None:
        nonlocal midpoint_calls
        midpoint_calls += 1

    transition.start(old_surf, _on_mid)
    if style == "none":
        assert not transition.is_active
        assert midpoint_calls == 1
        return

    assert transition.is_active
    transition.update(0.05)  # 25%
    transition.render(live_surf)
    if style in ("shutter_wipe", "fade"):
        assert midpoint_calls == 0
    else:
        assert midpoint_calls == 1

    transition.update(0.06)  # 55% -> crosses midpoint
    assert midpoint_calls == 1
    transition.render(live_surf)

    transition.update(0.15)  # 100% -> finished
    assert not transition.is_active
    assert midpoint_calls == 1


def test_full_navigation_flow_transitions_and_pause_menu():
    """Tests Main Menu -> Selector -> Game -> Pause Menu (Continue / Selector / Main Menu)."""
    app = _build_app(show_start_menu=True, transition_config=DEFAULT_TRANSITION_CONFIG)
    app.is_running = True

    # 1. Start Menu -> START -> smooth transition -> Puzzle Selector
    assert app.screen_mode == "menu"
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    # Inputs are safely ignored mid-transition
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.is_running is True

    # Halfway through 280 ms transition switches scene cleanly at midpoint
    app.update_animations(dt=DEFAULT_TRANSITION_CONFIG.duration_s * 0.55)
    assert app.screen_mode == "selector"
    assert app.is_transitioning
    app.update_animations(dt=DEFAULT_TRANSITION_CONFIG.duration_s * 0.55)
    assert not app.is_transitioning

    # 2. In Puzzle Selector: pick 4x4 puzzle (index 2) and click DEPLOY -> Game
    app.handle_key_event(pygame.K_DOWN)
    app.handle_key_event(pygame.K_DOWN)
    assert app.puzzle_selector.selected_index == 2
    app.handle_click_event(app.puzzle_selector.btn_deploy_rect.center)
    assert app.is_transitioning
    app.finish_animations()
    assert app.screen_mode == "game"
    assert app.state is not None and app.state.n == 4
    assert app.active_puzzle_id == "sector_gamma_4x4"

    # 3. Gameplay -> Esc opens Pause Menu, freezes session timer & pauses Auto Solve
    app.update_animations(dt=1.5, mouse_pos=(0, 0))
    elapsed_before_pause = app._session_elapsed_s
    assert elapsed_before_pause >= 1.5

    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.is_open
    assert app.overlay.active_kind == "pause_menu"
    assert app.overlay.pause_selected_action == "continue"

    app.overlay.finish_animations()
    app.update_animations(dt=2.0, mouse_pos=(0, 0))
    assert app._session_elapsed_s == elapsed_before_pause  # Timer frozen while paused

    # Render Pause Menu and confirm Acid Lime left accent rail
    app.render_frame(dt=0.0)
    assert (
        app.screen.get_at((2, app.overlay.band_rect.centery))[:3] == COLOR_ACCENT_LIME
    )

    # 3a. CONTINUE resumes gameplay cleanly
    app.handle_click_event(app.overlay.btn_pause_continue_rect.center)
    assert not app.overlay.is_open
    assert app.screen_mode == "game"

    # 3b. Pause -> PUZZLE SELECTOR transitions cleanly back to selector
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.active_kind == "pause_menu"
    app.handle_key_event(pygame.K_DOWN)
    assert app.overlay.pause_selected_action == "puzzle_selector"
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    app.finish_animations()
    assert app.screen_mode == "selector"
    assert not app.overlay.is_open

    # 3c. Selector -> DEPLOY -> Pause -> MAIN MENU transitions cleanly back to Main Menu
    app.handle_key_event(pygame.K_RETURN)
    app.finish_animations()
    assert app.screen_mode == "game"

    app.handle_key_event(pygame.K_ESCAPE)
    app.handle_key_event(pygame.K_m)
    assert app.is_transitioning
    app.finish_animations()
    assert app.screen_mode == "menu"
    assert not app.overlay.is_open

    # 4. Run multi-frame 60 FPS headless loop across an active transition
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    app.run(max_frames=25)
    assert not app.is_transitioning
    assert app.screen_mode == "selector"


def test_selector_and_transitions_boundary_4_isolation():
    """PuzzleSelectorMenu and SceneTransition never import griductive.logic or DPLL."""
    import griductive.gui.puzzle_selector  # noqa: F401
    import griductive.gui.transitions  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
