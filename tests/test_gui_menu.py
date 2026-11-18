"""Unit tests for the Graphic Realism Start Menu and GriductiveApp menu wiring."""

from __future__ import annotations

import os
import sys

import pygame
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"

import main as main_entry  # noqa: E402

from griductive.gui.app import GriductiveApp  # noqa: E402
from griductive.gui.fx import (  # noqa: E402
    AUTO_SOLVE_TICK_S,
    BUTTON_PRESS_PULSE_DURATION_S,
    BUTTON_SHEEN_DURATION_S,
    HOVER_DURATION_S,
    MENU_INTRO_DURATION_S,
    MENU_MATRIX_CYCLE_S,
    RETICLE_SNAP_DURATION_S,
)
from griductive.gui.menu import (  # noqa: E402
    BOTTOM_TAGLINE_TEXT,
    EYEBROW_TEXT,
    StartMenu,
    default_intro_state_path,
    load_intro_seen,
    save_intro_seen,
)
from griductive.gui.theme import (  # noqa: E402
    COLOR_ACCENT_LIME,
    COLOR_INVERT_BG,
    COLOR_STATUS_CRIMINAL,
    COLOR_STATUS_CRIMINAL_BG,
    COLOR_STRIPE_ALT,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)


@pytest.fixture(autouse=True)
def ensure_pygame():
    """Ensures Pygame is initialised for each test."""
    if not pygame.get_init():
        pygame.init()
    yield


def _build_menu_app(*, show_start_menu: bool = True) -> GriductiveApp:
    """Builds a GriductiveApp wired to the built-in multi-puzzle runtime."""
    state, engine, agent, options = main_entry.build_runtime(step_delay_s=0.0)
    return GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=show_start_menu,
    )


def test_start_menu_copy_layout_clicks_and_keyboard_navigation():
    """StartMenu exposes updated copy, grid-aligned tagline, non-overlapping controls & routing."""
    assert EYEBROW_TEXT == "DEDUCTION SYSTEM // DPLL-SAT"
    assert "TACTICAL" not in EYEBROW_TEXT
    assert BOTTOM_TAGLINE_TEXT == "Everything Is Here It Can Be Said That Nothing Is Here Too"

    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    menu = StartMenu(viewport)

    assert menu.selected_index == 0
    assert menu.selected_action == "start"
    assert viewport.contains(menu.btn_start_rect)
    assert viewport.contains(menu.btn_exit_rect)
    assert not menu.btn_start_rect.colliderect(menu.btn_exit_rect)
    assert not menu.left_stage_rect.colliderect(menu.right_wing_rect)
    assert menu.right_wing_rect.contains(menu.dossier_card_rect)
    assert menu.dossier_card_rect.contains(menu.schematic_rect)

    # Bottom-left tagline aligns with the Swiss-grid left column & sits cleanly below EXIT
    assert menu.left_stage_rect.contains(menu.tagline_rect)
    assert menu.tagline_rect.left == menu.btn_start_rect.left
    assert menu.tagline_rect.top > menu.btn_exit_rect.bottom
    assert not menu.tagline_rect.colliderect(menu.bottom_bar_rect)

    # Click hit-testing & optical click pulse
    assert menu.handle_click((10, 10)) is None
    assert menu.handle_click(menu.btn_exit_rect.center) == "exit"
    assert menu.selected_index == 1
    assert menu.click_pulse_progress == 0.0
    assert menu.handle_click(menu.btn_start_rect.center) == "start"
    assert menu.selected_index == 0
    assert menu.click_pulse_progress == 0.0

    # Pointer press recoil + drag-off cancel vs valid release
    menu.finish_animations()
    assert menu.handle_mouse_down(menu.btn_start_rect.center) == "start"
    assert menu.pressed_action == "start"
    _, pressed_pad, _ = menu.get_reticle_state()
    assert pressed_pad == 0
    # Releasing outside cancels without firing
    assert menu.handle_mouse_up((10, 10)) is None
    assert menu.pressed_action is None
    # Pressing EXIT and releasing on EXIT fires cleanly with click pulse
    assert menu.handle_mouse_down(menu.btn_exit_rect.center) == "exit"
    assert menu.handle_mouse_up(menu.btn_exit_rect.center) == "exit"
    assert menu.pressed_action is None
    assert menu.click_pulse_progress == 0.0
    menu.select_index(0)

    # Keyboard cycling (Down/Up, W/S), Enter/Space activation, Esc exit
    assert menu.handle_key(pygame.K_DOWN) is None
    assert menu.selected_action == "exit"
    assert menu.handle_key(pygame.K_RETURN) == "exit"

    assert menu.handle_key(pygame.K_UP) is None
    assert menu.selected_action == "start"
    assert menu.handle_key(pygame.K_SPACE) == "start"

    assert menu.handle_key(pygame.K_s) is None
    assert menu.selected_action == "exit"
    assert menu.handle_key(pygame.K_w) is None
    assert menu.selected_action == "start"

    assert menu.handle_key(pygame.K_ESCAPE) == "exit"
    assert menu.selected_index == 1


def test_start_menu_deterministic_animations_and_visual_rendering():
    """Staggered intro, sheen, click pulse, ambient patrol, reticle snap, and color tokens."""
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    menu = StartMenu(viewport)
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))

    # Initial sequential intro choreography state (2.4 s + 16px stripe slide)
    assert menu.intro_progress == 0.0
    assert menu.is_animating()
    assert menu.current_stripe_offset() == 16
    assert menu.title_reveal_progress == 0.0
    assert menu.subheading_reveal_progress == 0.0
    assert menu.buttons_reveal_progress == 0.0
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Stage 1: Title reveals progressively left-to-right before Subheading or Buttons start
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.15, mouse_pos=(0, 0))
    assert 0.0 < menu.title_reveal_progress < 1.0
    assert menu.subheading_reveal_progress == 0.0
    assert menu.buttons_reveal_progress == 0.0
    assert 0 <= menu.current_stripe_offset() < 16
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Pause gap after Title finishes: Title == 1.0 while Subheading has not started yet
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.16, mouse_pos=(0, 0))
    assert menu.title_reveal_progress == 1.0
    assert menu.subheading_reveal_progress == 0.0
    assert menu.buttons_reveal_progress == 0.0

    # Stage 2: Subheading animates in after Title finishes; Buttons have not started yet
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.13, mouse_pos=(0, 0))
    assert menu.title_reveal_progress == 1.0
    assert 0.0 < menu.subheading_reveal_progress < 1.0
    assert menu.buttons_reveal_progress == 0.0
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Stage 3a: START button enters top-to-bottom after Subheading finishes; EXIT waits
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.22, mouse_pos=(0, 0))
    assert menu.subheading_reveal_progress == 1.0
    assert 0.0 < menu.start_button_reveal_progress < 1.0
    assert menu.exit_button_reveal_progress == 0.0
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Stage 3b: EXIT button enters top-to-bottom after START completes
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.11, mouse_pos=(0, 0))
    assert menu.start_button_reveal_progress == 1.0
    assert 0.0 < menu.exit_button_reveal_progress < 1.0
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Stage 4 completes full 2.4 s sequential choreography
    menu.update_animations(dt=MENU_INTRO_DURATION_S * 0.30, mouse_pos=(0, 0))
    assert menu.intro_progress == 1.0
    assert menu.current_stripe_offset() == 0
    assert not menu.is_animating()

    # Quantized 120 ms pixel-matrix loader clock advances phase deterministically
    phase_before = menu.loader_phase
    menu.update_animations(dt=AUTO_SOLVE_TICK_S * 2.0, mouse_pos=(0, 0))
    assert menu.loader_phase == (phase_before + 2) % 64

    # Calm ambient 3x3 schematic patrol cycles deterministically on 1.8 s cadence
    patrol_before = menu.matrix_patrol_index
    menu.update_animations(dt=MENU_MATRIX_CYCLE_S, mouse_pos=(0, 0))
    assert menu.matrix_patrol_index == (patrol_before + 1) % 4
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Focus change triggers 120 ms reticle lock-on snap (+6px -> +2px)
    menu.select_index(1)
    assert menu.is_reticle_snapping()
    _, start_pad, start_prog = menu.get_reticle_state()
    assert start_pad == 6
    assert start_prog == 0.0

    menu.update_animations(dt=RETICLE_SNAP_DURATION_S * 0.5, mouse_pos=(0, 0))
    assert menu.is_reticle_snapping()
    mid_rect, mid_pad, _ = menu.get_reticle_state()
    assert 2 <= mid_pad < 6
    assert menu.btn_start_rect.y < mid_rect.y <= menu.btn_exit_rect.y

    menu.update_animations(dt=RETICLE_SNAP_DURATION_S, mouse_pos=(0, 0))
    assert not menu.is_reticle_snapping()
    end_rect, end_pad, end_prog = menu.get_reticle_state()
    assert end_rect == menu.btn_exit_rect
    assert end_pad == 2
    assert end_prog == 1.0

    # Mouse entry into START focuses it, drives 70 ms hover blend, and starts 180 ms sheen
    menu.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=menu.btn_start_rect.center)
    assert menu.selected_index == 0
    assert 0.0 < menu.sheen_progress("start") < 1.0
    menu.render(surface, mouse_pos=menu.btn_start_rect.center, puzzle_count=4, active_grid_size=3)

    menu.update_animations(dt=BUTTON_SHEEN_DURATION_S, mouse_pos=menu.btn_start_rect.center)
    assert menu.hover_progress("start") == 1.0
    assert menu.hover_progress("exit") == 0.0
    assert menu.sheen_progress("start") == 1.0

    # Click pulse advances smoothly over 140 ms and settles cleanly
    menu.trigger_click_feedback("start")
    assert menu.is_animating()
    assert menu.click_pulse_progress == 0.0
    menu.update_animations(dt=BUTTON_PRESS_PULSE_DURATION_S * 0.5, mouse_pos=(0, 0))
    assert 0.0 < menu.click_pulse_progress < 1.0
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)
    menu.update_animations(dt=BUTTON_PRESS_PULSE_DURATION_S, mouse_pos=(0, 0))
    assert menu.click_pulse_progress == 1.0
    assert not menu.is_animating()

    # Render settled START focused state onto headless surface and verify visual tokens
    menu.finish_animations()
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    # Focused START CTA -> Acid Lime fill
    assert (
        surface.get_at((menu.btn_start_rect.left + 10, menu.btn_start_rect.top + 6))[:3]
        == COLOR_ACCENT_LIME
    )
    # Right wing contains 45-degree diagonal matte stripes
    wing = menu.right_wing_rect
    wing_pixels = {
        surface.get_at((x, wing.top + 14))[:3] for x in range(wing.left + 8, wing.left + 44)
    }
    assert COLOR_STRIPE_ALT in wing_pixels

    # Render EXIT focused state -> START turns Stark White with Acid Lime rail; EXIT turns Crimson
    menu.select_index(1)
    menu.finish_animations()
    menu.render(surface, mouse_pos=(0, 0), puzzle_count=4, active_grid_size=3)

    assert (
        surface.get_at((menu.btn_start_rect.left + 1, menu.btn_start_rect.centery))[:3]
        == COLOR_ACCENT_LIME
    )
    assert (
        surface.get_at((menu.btn_start_rect.left + 10, menu.btn_start_rect.top + 6))[:3]
        == COLOR_INVERT_BG
    )
    assert (
        surface.get_at((menu.btn_exit_rect.left + 1, menu.btn_exit_rect.centery))[:3]
        == COLOR_STATUS_CRIMINAL
    )
    assert (
        surface.get_at((menu.btn_exit_rect.left + 10, menu.btn_exit_rect.top + 6))[:3]
        == COLOR_STATUS_CRIMINAL_BG
    )

    # Once intro has been seen, reset() keeps intro settled (plays strictly once)
    assert menu.intro_seen is True
    menu.reset()
    assert menu.selected_index == 0
    assert menu.intro_progress == 1.0
    assert menu.pressed_action is None

    # Explicit replay_intro=True resets intro progress for opt-in replay
    menu.reset(replay_intro=True)
    assert menu.intro_seen is False
    assert menu.intro_progress == 0.0


def test_start_menu_intro_persists_seen_state_across_launches(tmp_path):
    """Intro animation plays strictly once and persists intro_seen across app launches."""
    state_path = tmp_path / "config" / "menu_state.json"
    assert not load_intro_seen(state_path)

    # First launch: intro has not been seen yet -> starts at 0.0 and plays sequentially
    state, engine, agent, options = main_entry.build_runtime(step_delay_s=0.0)
    app1 = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=True,
        intro_state_path=state_path,
    )
    assert app1.start_menu.intro_seen is False
    assert app1.start_menu.intro_progress == 0.0

    # Advancing through the full intro marks it seen and persists to JSON on disk
    app1.update_animations(dt=MENU_INTRO_DURATION_S, mouse_pos=(0, 0))
    assert app1.start_menu.intro_progress == 1.0
    assert app1.start_menu.intro_seen is True
    assert state_path.exists()
    assert load_intro_seen(state_path) is True

    # Returning to Start Menu in the same session does NOT replay the intro
    app1.open_start_menu(animate=False)
    assert app1.start_menu.intro_progress == 1.0
    assert not app1.start_menu.is_animating()

    # Second launch pointing to the same state file skips the intro immediately
    app2 = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=True,
        intro_state_path=state_path,
    )
    assert app2.start_menu.intro_seen is True
    assert app2.start_menu.intro_progress == 1.0
    assert not app2.start_menu.is_animating()

    # Leaving Start Menu early (mid-intro) also persists intro_seen so it never replays
    early_path = tmp_path / "early" / "menu_state.json"
    app3 = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=True,
        intro_state_path=early_path,
    )
    assert app3.start_menu.intro_progress == 0.0
    app3.handle_click_event(app3.start_menu.btn_start_rect.center)
    assert app3.start_menu.intro_seen is True
    assert load_intro_seen(early_path) is True

    # Corrupt or malformed state files degrade safely to False without crashing
    bad_path = tmp_path / "corrupt.json"
    bad_path.write_text("{not-valid-json", encoding="utf-8")
    assert load_intro_seen(bad_path) is False
    assert save_intro_seen(False, state_path) is True
    assert load_intro_seen(state_path) is False


def test_app_start_menu_isolation_transitions_and_exit():
    """GriductiveApp isolates gameplay on Start Menu, transitions to Selector on START, exits."""
    app = _build_menu_app(show_start_menu=True)
    app.is_running = True

    assert app.is_in_menu
    assert app.screen_mode == "menu"

    # Gameplay shortcuts and board clicks must NOT leak through while in Start Menu
    app.handle_key_event(pygame.K_l)
    assert not app.overlay.is_open
    app.handle_key_event(pygame.K_h)
    assert app.hinted_cell is None
    app.handle_key_event(pygame.K_a)
    assert not app.is_auto_solving

    # Session timer does not tick while waiting on the Start Menu
    app.update_animations(dt=3.0, mouse_pos=(0, 0))
    assert app._session_elapsed_s == 0.0

    # Clicking START begins smooth scene transition into Puzzle Selector
    app.handle_click_event(app.start_menu.btn_start_rect.center)
    assert app.is_transitioning
    app.finish_animations()
    assert not app.is_in_menu
    assert app.is_in_selector
    assert app.screen_mode == "selector"
    assert app.is_running is True

    # Pressing Enter in Puzzle Selector deploys the selected puzzle into gameplay
    app.handle_key_event(pygame.K_RETURN)
    assert app.is_transitioning
    app.finish_animations()
    assert app.screen_mode == "game"

    # Gameplay controls work normally after entering game
    app.handle_key_event(pygame.K_RIGHT)
    assert app.selected_cell == "A1"
    app.update_animations(dt=1.0, mouse_pos=(0, 0))
    assert app._session_elapsed_s >= 1.0

    # Returning to Start Menu pauses Auto Solve and closes overlays
    app.open_load_picker()
    assert app.overlay.is_open
    app.open_start_menu()
    assert app.is_in_menu
    assert not app.overlay.is_open
    assert app.start_menu.selected_index == 0

    # Keyboard Enter on START enters Puzzle Selector; returning and pressing Esc exits cleanly
    app.handle_key_event(pygame.K_RETURN)
    app.finish_animations()
    assert app.screen_mode == "selector"

    app.open_start_menu()
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.is_running is False

    # Clicking EXIT on Start Menu also exits cleanly
    app.is_running = True
    app.open_start_menu()
    app.handle_click_event(app.start_menu.btn_exit_rect.center)
    assert app.is_running is False


def test_start_menu_headless_smoke_loop_main_wiring_and_boundary_4(monkeypatch):
    """Runs 60 FPS headless frames in Start Menu, checks main() menu flag, and checks Boundary 4."""
    app = _build_menu_app(show_start_menu=True)
    app.run(max_frames=20)
    assert 0.0 < app.start_menu.intro_progress < 1.0
    app.start_menu.update_animations(dt=MENU_INTRO_DURATION_S, mouse_pos=(0, 0))
    assert app.start_menu.intro_progress == 1.0

    # Verify Source/main.py launches GriductiveApp with show_start_menu=True
    captured: dict[str, object] = {}

    class _StubApp:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def run(self) -> None:
            captured["ran"] = True

    monkeypatch.setattr(main_entry, "GriductiveApp", _StubApp)
    assert main_entry.main() == 0
    assert captured.get("show_start_menu") is True
    assert captured.get("intro_state_path") == default_intro_state_path()
    assert captured.get("ran") is True

    # Boundary 4: StartMenu must never import CNF encoder or DPLL solver
    import griductive.gui.menu  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
