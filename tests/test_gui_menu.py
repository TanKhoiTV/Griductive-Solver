"""Unit tests for the Graphic Realism Start Menu and GriductiveApp menu wiring."""

from __future__ import annotations

import os
import sys

import pygame
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"

import main as main_entry  # noqa: E402

from griductive.gui.app import GriductiveApp  # noqa: E402
from griductive.gui.audio import (  # noqa: E402
    DEFAULT_FADE_IN_MS,
    DEFAULT_FADE_OUT_MS,
    DEFAULT_MENU_MUSIC_VOLUME,
    MENU_MUSIC_FILENAME,
    MENU_MUSIC_PATH,
    MenuMusicController,
)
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
    EYEBROW_TEXT,
    StartMenu,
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
    """StartMenu exposes updated copy, non-overlapping controls & routing."""
    assert EYEBROW_TEXT == "DEDUCTION SYSTEM // DPLL-SAT"
    assert "TACTICAL" not in EYEBROW_TEXT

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
    assert not hasattr(menu, "tagline_rect")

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


def test_start_menu_intro_plays_once_per_launch_and_replays_on_new_launch():
    """Intro plays once per app launch: skipped on menu return, replayed on fresh launch."""
    # Launch 1: intro has not played yet in this session -> starts at 0.0
    app1 = _build_menu_app(show_start_menu=True)
    assert app1.start_menu.intro_seen is False
    assert app1.start_menu.intro_progress == 0.0

    # Advancing through the full intro marks it seen for the rest of this launch
    app1.update_animations(dt=MENU_INTRO_DURATION_S, mouse_pos=(0, 0))
    assert app1.start_menu.intro_progress == 1.0
    assert app1.start_menu.intro_seen is True

    # Returning to Start Menu in the same session does NOT replay the intro
    app1.open_puzzle_selector(animate=False)
    app1.open_start_menu(animate=False)
    assert app1.start_menu.intro_progress == 1.0
    assert not app1.start_menu.is_animating()

    app1.open_puzzle_selector(animate=True)
    app1.finish_animations()
    app1.open_start_menu(animate=True)
    app1.finish_animations()
    assert app1.start_menu.intro_progress == 1.0
    assert app1.start_menu.intro_seen is True

    # Leaving Start Menu early (mid-intro) also marks it seen for the rest of that launch
    app_early = _build_menu_app(show_start_menu=True)
    assert app_early.start_menu.intro_progress == 0.0
    app_early.handle_click_event(app_early.start_menu.btn_start_rect.center)
    app_early.finish_animations()
    assert app_early.start_menu.intro_seen is True
    app_early.open_start_menu(animate=False)
    assert app_early.start_menu.intro_progress == 1.0

    # Launch 2 (fresh GriductiveApp instance): plays the intro cleanly once again
    app2 = _build_menu_app(show_start_menu=True)
    assert app2.start_menu.intro_seen is False
    assert app2.start_menu.intro_progress == 0.0
    assert app2.start_menu.is_animating()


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
    assert captured.get("ran") is True

    # Boundary 4: StartMenu and menu audio must never import CNF encoder or DPLL solver
    import griductive.gui.audio  # noqa: F401
    import griductive.gui.menu  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules


class _StubMusic:
    """Deterministic stub replacing ``pygame.mixer.music`` for unit tests."""

    def __init__(self) -> None:
        self.loaded: list[str] = []
        self.volumes: list[float] = []
        self.play_calls: list[tuple[int, int]] = []
        self.fadeout_calls: list[int] = []
        self.stop_calls: int = 0

    def load(self, path: str) -> None:
        self.loaded.append(path)

    def set_volume(self, value: float) -> None:
        self.volumes.append(value)

    def play(self, loops: int = 0, fade_ms: int = 0) -> None:
        self.play_calls.append((loops, fade_ms))

    def fadeout(self, ms: int) -> None:
        self.fadeout_calls.append(ms)

    def stop(self) -> None:
        self.stop_calls += 1


class _StubMixer:
    """Deterministic stub replacing ``pygame.mixer``."""

    def __init__(self, *, fail_init: bool = False) -> None:
        self._inited = False
        self._fail_init = fail_init
        self.music = _StubMusic()

    def get_init(self) -> tuple[int, int, int] | None:
        return (44100, -16, 2) if self._inited else None

    def init(self) -> None:
        if self._fail_init:
            raise pygame.error("No available audio device")
        self._inited = True


def test_menu_music_loops_only_in_start_menu_and_handles_errors(tmp_path):
    """Menu BGM plays looping strictly in Start Menu, stops elsewhere, and degrades safely."""
    assert MENU_MUSIC_FILENAME == "Everything Is Here It Can Be Said That Nothing Is Here Too.mp3"
    assert MENU_MUSIC_PATH.is_file()

    # 1. Verify single-play (loops=0) & fade behaviour on MenuMusicController
    mixer = _StubMixer()
    controller = MenuMusicController(mixer_backend=mixer, enabled=True)
    assert controller.start() is True
    assert controller.is_playing is True
    assert controller.has_played is True
    assert mixer.music.loaded == [str(MENU_MUSIC_PATH)]
    assert mixer.music.volumes == [DEFAULT_MENU_MUSIC_VOLUME]
    assert mixer.music.play_calls == [(0, DEFAULT_FADE_IN_MS)]

    # Subsequent start call does not reload/restart once already played
    assert controller.start() is True
    assert len(mixer.music.play_calls) == 1

    # Volume updates clamp cleanly
    controller.set_volume(1.5)
    assert controller.volume == 1.0
    assert mixer.music.volumes[-1] == 1.0

    # Stopping with fade uses fadeout; shutdown stops cleanly
    controller.stop(fade=True)
    assert controller.is_playing is False
    assert mixer.music.fadeout_calls == [DEFAULT_FADE_OUT_MS]

    # 2. Verify GriductiveApp scopes music strictly to screen_mode == "menu" (plays once)
    app_mixer = _StubMixer()
    app_music = MenuMusicController(mixer_backend=app_mixer, enabled=True)
    state, engine, agent, options = main_entry.build_runtime(step_delay_s=0.0)
    app = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=True,
        menu_music=app_music,
    )
    app.is_running = True
    assert app.is_in_menu
    assert app.menu_music.is_playing is True
    assert app_mixer.music.play_calls == [(0, DEFAULT_FADE_IN_MS)]

    # START -> Puzzle Selector stops/fades out menu music immediately
    app.handle_click_event(app.start_menu.btn_start_rect.center)
    assert app.menu_music.is_playing is False
    app.finish_animations()
    assert app.is_in_selector
    assert app.menu_music.is_playing is False

    # DEPLOY -> Gameplay remains silent
    app.handle_key_event(pygame.K_RETURN)
    app.finish_animations()
    assert app.screen_mode == "game"
    assert app.menu_music.is_playing is False

    # Pause Menu in gameplay remains silent
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.overlay.is_open
    assert app.menu_music.is_playing is False

    # Returning to Main Menu from Pause does NOT replay music (plays once per session)
    app.handle_key_event(pygame.K_m)
    app.finish_animations()
    assert app.is_in_menu
    assert app.menu_music.is_playing is False
    assert len(app_mixer.music.play_calls) == 1

    # Exiting from Start Menu shuts music down cleanly
    app.handle_key_event(pygame.K_ESCAPE)
    assert app.is_running is False
    assert app.menu_music.is_playing is False
    assert len(app_mixer.music.fadeout_calls) >= 1

    # Launching directly into gameplay (show_start_menu=False) never plays menu music
    game_mixer = _StubMixer()
    game_app = GriductiveApp(
        state=state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id,
        show_start_menu=False,
        menu_music=MenuMusicController(mixer_backend=game_mixer, enabled=True),
    )
    assert game_app.menu_music.is_playing is False
    assert game_mixer.music.play_calls == []

    # 3. Graceful degradation on mixer init failure or missing audio file
    failing = MenuMusicController(mixer_backend=_StubMixer(fail_init=True), enabled=True)
    assert failing.start() is False
    assert failing.is_playing is False

    missing = MenuMusicController(
        track_path=tmp_path / "missing.mp3",
        mixer_backend=_StubMixer(),
        enabled=True,
    )
    assert missing.start() is False
    assert missing.is_playing is False


def test_menu_button_ux_unified_between_keyboard_and_mouse():
    """Buttons maintain fixed geometry and stationary labels unified with keyboard navigation."""
    viewport = pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
    menu = StartMenu(viewport, skip_intro=True)

    # Keyboard navigation updates focus without pushing content
    menu.handle_key(pygame.K_DOWN)
    assert menu.selected_index == 1
    menu.handle_key(pygame.K_UP)
    assert menu.selected_index == 0

    # Mouse hover updates focus without pushing content
    menu.update_animations(dt=0.0, mouse_pos=(0, 0))
    menu.update_animations(dt=HOVER_DURATION_S * 0.5, mouse_pos=menu.btn_exit_rect.center)
    assert menu.selected_index == 1

    # Full screen render mid-hover succeeds without errors
    surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    menu.render(surface, mouse_pos=menu.btn_exit_rect.center, puzzle_count=4, active_grid_size=3)

    # Content geometry is 100% identical between hover_t = 0.0 and hover_t = 1.0 (no push-out shift)
    for action in ("start", "exit"):
        btn_rect = menu.btn_start_rect if action == "start" else menu.btn_exit_rect
        surf_rest = pygame.Surface(btn_rect.size, pygame.SRCALPHA)
        surf_hover = pygame.Surface(btn_rect.size, pygame.SRCALPHA)

        menu._paint_button_contents(
            surf_rest,
            rect=pygame.Rect(0, 0, btn_rect.width, btn_rect.height),
            action=action,
            index_tag="01",
            label="TEST",
            subtitle="SUB",
            key_label="Key",
            bg=(10, 10, 10),
            border=(20, 20, 20),
            rail_color=(200, 240, 70),
            text_color=(255, 255, 255),
            sub_color=(200, 200, 200),
            idx_color=(255, 255, 255),
            sep_color=(100, 100, 100),
            key_bg=(50, 50, 50),
            key_fg=(255, 255, 255),
            hover_t=0.0,
            sheen_color=(0, 0, 0, 0),
        )
        menu._paint_button_contents(
            surf_hover,
            rect=pygame.Rect(0, 0, btn_rect.width, btn_rect.height),
            action=action,
            index_tag="01",
            label="TEST",
            subtitle="SUB",
            key_label="Key",
            bg=(10, 10, 10),
            border=(20, 20, 20),
            rail_color=(200, 240, 70),
            text_color=(255, 255, 255),
            sub_color=(200, 200, 200),
            idx_color=(255, 255, 255),
            sep_color=(100, 100, 100),
            key_bg=(50, 50, 50),
            key_fg=(255, 255, 255),
            hover_t=1.0,
            sheen_color=(0, 0, 0, 0),
        )

        for x in range(btn_rect.width):
            for y in range(btn_rect.height):
                assert surf_rest.get_at((x, y)) == surf_hover.get_at((x, y))

