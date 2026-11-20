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
    BOARD_INTRO_DURATION_S,
    BUTTON_PRESS_PULSE_DURATION_S,
    CLUE_SCAN_DURATION_S,
    HOVER_DURATION_S,
    RETICLE_SNAP_DURATION_S,
    SELECTOR_INTRO_DURATION_S,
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

    # 450 ms entrance cascade & 16px stripe slide
    assert selector.intro_progress == 0.0
    assert selector.intro_seen is False
    assert selector.current_stripe_offset() == 16
    # Surface render at intro_progress == 0.0 executes cleanly (hidden rows skipped)
    pre_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    selector.render(pre_surf, mouse_pos=(0, 0))
    selector.update_animations(dt=SELECTOR_INTRO_DURATION_S, mouse_pos=(0, 0))
    assert selector.intro_progress == 1.0
    assert selector.intro_seen is True
    assert selector.current_stripe_offset() == 0

    # Once intro has been seen, reset() keeps selector settled (plays strictly once per launch)
    selector.reset()
    assert selector.intro_seen is True
    assert selector.intro_progress == 1.0

    # Explicit replay_intro=True resets intro progress for opt-in replay
    selector.reset(replay_intro=True)
    assert selector.intro_seen is False
    assert selector.intro_progress == 0.0
    selector.finish_animations()
    assert selector.intro_seen is True
    assert selector.intro_progress == 1.0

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


def test_puzzle_selector_advanced_animations_and_tactile_feedback():
    """PuzzleSelectorMenu supports scanline sweep, row hover, press recoil, and confirm pulse."""
    _, _, _, options = main_entry.build_runtime(step_delay_s=0.0)
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    selector = PuzzleSelectorMenu(viewport, options=options, active_puzzle_id=options[0].puzzle_id)
    selector.finish_animations()
    assert not selector.is_animating()

    # Selecting a new index triggers wireframe optical scanline & telemetry flash
    selector.select_index(1)
    assert selector.selected_index == 1
    assert selector.schematic_scan_progress == 0.0
    assert selector.telemetry_flash_progress == 0.0
    assert selector.is_animating()

    # Render while scanline sweep is active (tests scanline beam & wash draw paths)
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    selector.render(surface, mouse_pos=(0, 0))

    # Advance scanline and telemetry flash
    selector.update_animations(dt=CLUE_SCAN_DURATION_S, mouse_pos=(0, 0))
    assert selector.schematic_scan_progress == 1.0
    assert selector.telemetry_flash_progress == 1.0

    # Pointer press recoil on DEPLOY button
    selector.handle_mouse_down(selector.btn_deploy_rect.center)
    assert selector.pressed_action == "deploy"

    # Mouse release triggers action and optical confirm pulse
    act = selector.handle_mouse_up(selector.btn_deploy_rect.center)
    assert act == "deploy"
    assert selector.pressed_action is None
    assert selector.click_pulse_progress == 0.0
    assert selector.is_animating()

    # Render while pulse is expanding
    selector.render(surface, mouse_pos=(0, 0))
    selector.update_animations(dt=BUTTON_PRESS_PULSE_DURATION_S, mouse_pos=(0, 0))
    assert selector.click_pulse_progress == 1.0

    # Pointer press recoil on selected row
    row1_pos = selector.row_rects[1].center
    selector.handle_mouse_down(row1_pos)
    assert selector.pressed_action == "row_1"
    reticle_rect, pad, _ = selector.get_reticle_state()
    assert reticle_rect is not None
    # End pad is tightened to 0 on pressed row
    assert pad == 0

    # Row release on same row returns deploy if already selected, or select_option
    act_row = selector.handle_mouse_up(row1_pos)
    assert act_row == "deploy"
    assert selector.selected_index == 1

    # Mouse down on another row (row 0) and release selects it
    row0_pos = selector.row_rects[0].center
    selector.handle_mouse_down(row0_pos)
    assert selector.pressed_action == "row_0"
    act_row0 = selector.handle_mouse_up(row0_pos)
    assert act_row0 == "select_option"
    assert selector.selected_index == 0

    # Per-row hover interpolation
    selector.update_animations(dt=HOVER_DURATION_S, mouse_pos=selector.row_rects[1].center)
    assert selector.row_hover_progress(1) == 1.0
    assert selector.row_hover_progress(0) == 0.0

    # finish_animations instantly completes everything
    selector.select_index(2)
    assert selector.schematic_scan_progress == 0.0
    selector.finish_animations()
    assert selector.schematic_scan_progress == 1.0
    assert selector.telemetry_flash_progress == 1.0
    assert selector.click_pulse_progress == 1.0
    assert selector.pressed_action is None
    assert not selector.is_animating()


@pytest.mark.parametrize("direction", ("left_to_right", "right_to_left"))
def test_scene_transition_three_phase_slide_curtain_and_async_hold(direction):
    """Unified slide_curtain executes Enter -> Hold (Load) -> Exit continuously without jumps."""
    assert "slide_curtain" in TRANSITION_RENDERERS
    assert "none" in TRANSITION_RENDERERS

    cfg = TransitionConfig(
        style="slide_curtain",
        enter_duration_s=0.20,
        hold_duration_s=0.10,
        exit_duration_s=0.20,
        direction=direction,
        accent_color=COLOR_ACCENT_CYAN,
    )
    assert cfg.duration_s == pytest.approx(0.50)
    transition = SceneTransition(cfg)

    old_color = (20, 30, 40)
    new_color = (60, 70, 80)
    old_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    old_surf.fill(old_color)
    live_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    live_surf.fill(new_color)

    load_calls = 0
    is_ready = False

    def _on_load() -> None:
        nonlocal load_calls
        load_calls += 1

    transition.start(old_surf, _on_load, is_ready=lambda: is_ready)
    assert transition.is_active
    assert transition.phase == "enter"
    assert load_calls == 0

    # Phase 1 (Enter): curtain slides from off-screen toward x = 0 while old scene remains visible
    start_offset = -WINDOW_WIDTH if direction == "left_to_right" else WINDOW_WIDTH
    assert transition.curtain_offset_x(WINDOW_WIDTH) == start_offset

    transition.update(0.05)  # 25% of enter
    assert transition.phase == "enter"
    assert load_calls == 0
    mid_enter_offset = transition.curtain_offset_x(WINDOW_WIDTH)
    if direction == "left_to_right":
        assert -WINDOW_WIDTH < mid_enter_offset < 0
    else:
        assert 0 < mid_enter_offset < WINDOW_WIDTH

    live_surf.fill(new_color)
    transition.render(live_surf)
    # Uncovered far side during Enter must still show the frozen old snapshot
    uncovered_x = WINDOW_WIDTH - 10 if direction == "left_to_right" else 10
    assert live_surf.get_at((uncovered_x, 120))[:3] == old_color

    # Finish Enter -> enters Hold at exact offset_x == 0 (100% full-screen coverage)
    transition.update(0.15)
    assert transition.phase == "hold"
    assert transition.curtain_offset_x(WINDOW_WIDTH) == 0
    assert load_calls == 0

    # Phase 2 (Hold): executes on_load once fully covered and holds until hold_duration_s & ready
    transition.update(0.05)
    assert transition.phase == "hold"
    assert transition.curtain_offset_x(WINDOW_WIDTH) == 0
    assert transition.load_completed
    assert load_calls == 1

    live_surf.fill(new_color)
    transition.render(live_surf)
    # Both left and right regions are completely covered by the obsidian curtain during Hold
    assert live_surf.get_at((10, 120))[:3] == COLOR_BG
    assert live_surf.get_at((WINDOW_WIDTH - 10, 120))[:3] == COLOR_BG

    # Even after hold_duration_s passes, curtain stays locked at 0 while is_ready() is False
    transition.update(0.10)
    assert transition.phase == "hold"
    assert transition.curtain_offset_x(WINDOW_WIDTH) == 0
    assert load_calls == 1

    # Once background load finishes (is_ready -> True), Phase 3 (Exit) begins smoothly
    is_ready = True
    transition.update(0.10)  # 50% of exit
    assert transition.phase == "exit"
    mid_exit_offset = transition.curtain_offset_x(WINDOW_WIDTH)
    if direction == "left_to_right":
        assert 0 < mid_exit_offset < WINDOW_WIDTH
    else:
        assert -WINDOW_WIDTH < mid_exit_offset < 0

    live_surf.fill(new_color)
    transition.render(live_surf)
    # Uncovered trailing side during Exit must reveal the newly loaded live scene
    revealed_x = 10 if direction == "left_to_right" else WINDOW_WIDTH - 10
    assert live_surf.get_at((revealed_x, 120))[:3] == new_color

    # Finish Exit -> idle, on_load still called strictly once
    transition.update(0.12)
    assert not transition.is_active
    assert transition.phase == "idle"
    assert load_calls == 1


def test_scene_transition_none_style_executes_immediately():
    """The 'none' transition style runs on_load synchronously and never activates animation."""
    cfg = TransitionConfig(style="none")
    assert cfg.duration_s == 0.0
    transition = SceneTransition(cfg)
    calls = 0

    def _on_load() -> None:
        nonlocal calls
        calls += 1

    transition.start(None, _on_load)
    assert not transition.is_active
    assert transition.phase == "idle"
    assert calls == 1


def _assert_unified_three_phase_transition(
    app: GriductiveApp,
    expected_from: str,
    expected_to: str,
) -> None:
    """Asserts that an active app transition completes Enter -> Hold -> Exit cleanly."""
    cfg = app.scene_transition.config
    assert cfg.style == "slide_curtain"
    assert app.is_transitioning
    assert app.scene_transition.phase == "enter"
    assert app.screen_mode == expected_from

    # Step 1: Enter (slide in until fully covered) — target scene has not swapped yet
    app.update_animations(dt=cfg.enter_duration_s * 0.5)
    assert app.is_transitioning
    assert app.scene_transition.phase == "enter"
    assert app.screen_mode == expected_from
    app.render_frame(dt=0.0)

    # Complete Enter -> enter Hold at exact full-screen cover (offset_x == 0)
    app.update_animations(dt=cfg.enter_duration_s * 0.5)
    assert app.is_transitioning
    assert app.scene_transition.phase == "hold"
    assert app.scene_transition.curtain_offset_x(WINDOW_WIDTH) == 0
    app.render_frame(dt=0.0)

    # Step 2: Hold — scene data loads underneath while curtain stays 100% covering viewport
    app.update_animations(dt=cfg.hold_duration_s * 0.5)
    assert app.is_transitioning
    assert app.scene_transition.phase == "hold"
    assert app.scene_transition.curtain_offset_x(WINDOW_WIDTH) == 0
    assert app.screen_mode == expected_to
    app.render_frame(dt=0.0)

    # Finish Hold -> enter Exit (curtain MUST remain active and slide out smoothly!)
    app.update_animations(dt=cfg.hold_duration_s * 0.5)
    assert app.is_transitioning
    assert app.scene_transition.phase == "exit"

    # Step 3: Exit (slide out revealing new scene)
    app.update_animations(dt=cfg.exit_duration_s * 0.5)
    assert app.is_transitioning
    assert app.scene_transition.phase == "exit"
    assert app.scene_transition.curtain_offset_x(WINDOW_WIDTH) > 0
    app.render_frame(dt=0.0)

    # Complete Exit -> idle with new scene active
    app.update_animations(dt=cfg.exit_duration_s * 0.6)
    assert not app.is_transitioning
    assert app.scene_transition.phase == "idle"
    assert app.screen_mode == expected_to


def test_full_navigation_flow_transitions_and_pause_menu():
    """Tests unified 3-phase transitions across Menu <-> Selector <-> Game & Pause Menu."""
    app = _build_app(show_start_menu=True, transition_config=DEFAULT_TRANSITION_CONFIG)
    app.is_running = True

    # 1. Start Menu -> START -> unified Enter/Hold/Exit -> Puzzle Selector
    assert app.screen_mode == "menu"
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    # Inputs are safely ignored mid-transition
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.is_running is True
    _assert_unified_three_phase_transition(app, "menu", "selector")

    # 1b. Puzzle Selector -> BACK -> unified Enter/Hold/Exit -> Main Menu -> back to Selector
    app.handle_key_event(pygame.K_ESCAPE)
    _assert_unified_three_phase_transition(app, "selector", "menu")
    app.handle_key_event(pygame.K_RETURN)
    _assert_unified_three_phase_transition(app, "menu", "selector")

    # 2. Puzzle Selector -> DEPLOY 4x4 puzzle -> unified Enter/Hold/Exit -> Gameplay
    # Regression guard: loading a puzzle inside Hold must NOT abort the Exit slide-out!
    app.handle_key_event(pygame.K_DOWN)
    app.handle_key_event(pygame.K_DOWN)
    assert app.puzzle_selector.selected_index == 2
    app.handle_click_event(app.puzzle_selector.btn_deploy_rect.center)
    _assert_unified_three_phase_transition(app, "selector", "game")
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

    # 3b. Gameplay (Pause) -> PUZZLE SELECTOR uses the same unified Enter/Hold/Exit transition
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.active_kind == "pause_menu"
    app.handle_key_event(pygame.K_DOWN)
    assert app.overlay.pause_selected_action == "puzzle_selector"
    app.handle_key_event(pygame.K_RETURN)
    _assert_unified_three_phase_transition(app, "game", "selector")
    assert not app.overlay.is_open

    # 3c. Selector -> DEPLOY -> Pause -> MAIN MENU uses the same unified transition
    app.handle_key_event(pygame.K_RETURN)
    app.finish_animations()
    assert app.screen_mode == "game"

    app.handle_key_event(pygame.K_ESCAPE)
    app.handle_key_event(pygame.K_m)
    _assert_unified_three_phase_transition(app, "game", "menu")
    assert not app.overlay.is_open

    # 4. Run multi-frame 60 FPS headless loop across an active 3-phase transition
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    app.run(max_frames=35)
    assert not app.is_transitioning
    assert app.screen_mode == "selector"


def test_puzzle_selector_intro_plays_once_per_app_launch():
    """Puzzle Selector entrance cascade plays strictly once per launch session."""
    app = _build_app(show_start_menu=True)
    assert app.is_in_menu
    assert app.puzzle_selector.intro_seen is False

    # 1. First visit to Puzzle Selector: cascade begins from 0.0
    app.open_puzzle_selector(animate=False)
    assert app.is_in_selector
    assert app.puzzle_selector.intro_seen is False
    assert app.puzzle_selector.intro_progress == 0.0

    # Advancing by SELECTOR_INTRO_DURATION_S settles the cascade and marks it seen
    app.update_animations(dt=SELECTOR_INTRO_DURATION_S, mouse_pos=(0, 0))
    assert app.puzzle_selector.intro_progress == 1.0
    assert app.puzzle_selector.intro_seen is True

    # 2. Deploy puzzle into gameplay
    app.handle_key_event(pygame.K_RETURN)
    app.finish_animations()
    assert app.screen_mode == "game"

    # 3. Return to Puzzle Selector from Pause Menu: already seen -> opens immediately settled (1.0)
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.is_open
    app.open_puzzle_selector(animate=False)
    assert app.is_in_selector
    assert app.puzzle_selector.intro_seen is True
    assert app.puzzle_selector.intro_progress == 1.0

    # 4. Return to Main Menu and open Puzzle Selector again: remains settled at 1.0
    app.open_start_menu(animate=False)
    assert app.is_in_menu
    app.open_puzzle_selector(animate=False)
    assert app.is_in_selector
    assert app.puzzle_selector.intro_seen is True
    assert app.puzzle_selector.intro_progress == 1.0


def test_selector_and_transitions_boundary_4_isolation():
    """PuzzleSelectorMenu and SceneTransition never import griductive.logic or DPLL."""
    import griductive.gui.puzzle_selector  # noqa: F401
    import griductive.gui.transitions  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules


def test_transition_config_custom_title_and_subtitle():
    """TransitionConfig supports custom title and subtitle rendering on slide curtain."""
    cfg = TransitionConfig(
        title="GRIDUCTIVE // SECTOR DEPLOYMENT",
        subtitle="INITIALIZING TACTICAL LOGIC MATRIX",
        accent_color=COLOR_ACCENT_CYAN,
    )
    assert cfg.title == "GRIDUCTIVE // SECTOR DEPLOYMENT"
    assert cfg.subtitle == "INITIALIZING TACTICAL LOGIC MATRIX"

    st = SceneTransition(default_config=cfg)
    surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    st.start(surf, lambda: None, config=cfg)
    st.render(surf)


def test_start_game_with_animate_triggers_entrance_cascade():
    """start_game(animate=True) initiates transition with sector title and cascades the board."""
    app = _build_app(show_start_menu=False)
    assert app.screen_mode == "game"
    assert app.board_renderer.intro_progress == 1.0

    # Start game with animation
    app.start_game(animate=True)
    assert app.scene_transition.is_active
    assert app.scene_transition.config.title == "GRIDUCTIVE // SECTOR DEPLOYMENT"
    assert app.scene_transition.config.accent_color == COLOR_ACCENT_CYAN

    # Complete the full-screen slide transition so game scene settles
    app.scene_transition.finish()
    assert app.board_renderer.is_intro_animating()
    assert app.board_renderer.intro_progress == 0.0

    # Advance halfway through board intro cascade
    app.update_animations(dt=BOARD_INTRO_DURATION_S / 2.0, mouse_pos=(0, 0))
    assert 0.45 < app.board_renderer.intro_progress < 0.55
    assert app.board_renderer.is_intro_animating()

    # Renders frame with header, board, and side panel buffers without error
    app.render_frame(dt=1.0 / 60.0)

    # Finish animations settles board cascade
    app.finish_animations()
    assert app.board_renderer.intro_progress == 1.0
    assert not app.board_renderer.is_intro_animating()


def test_load_puzzle_and_restart_animate_flag():
    """load_puzzle(animate=True) and restart(animate=True) trigger board entrance cascade."""
    app = _build_app(show_start_menu=False)
    app.finish_animations()
    assert app.board_renderer.intro_progress == 1.0

    # load_puzzle with animate=True
    app.load_puzzle(app.state, animate=True)
    assert app.board_renderer.is_intro_animating()
    assert app.board_renderer.intro_progress == 0.0
    app.finish_animations()
    assert app.board_renderer.intro_progress == 1.0

    # restart with animate=True
    app.restart(animate=True)
    assert app.board_renderer.is_intro_animating()
    assert app.board_renderer.intro_progress == 0.0
    app.finish_animations()
    assert app.board_renderer.intro_progress == 1.0
