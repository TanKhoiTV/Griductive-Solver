"""Playable interface. Coarse calls into the engine and the agent only (role B)."""

from __future__ import annotations

from griductive.gui.app import GriductiveApp, ScreenMode, launch_gui
from griductive.gui.audio import MENU_MUSIC_PATH, MenuMusicController
from griductive.gui.avatar import (
    AvatarProfile,
    AvatarRenderer,
    FallbackStrategy,
    Gender,
    GenderPredictor,
    clear_avatar_cache,
    draw_avatar,
    generate_avatar_profile,
    predict_gender,
    render_avatar_surface,
)
from griductive.gui.board import BoardRenderer
from griductive.gui.clue_view import format_clue_text
from griductive.gui.controls import ControlsBar
from griductive.gui.menu import (
    MenuAction,
    StartMenu,
    default_intro_state_path,
    load_intro_seen,
    save_intro_seen,
)
from griductive.gui.overlays import ModalOverlay, OverlayKind, PuzzleOption, SolvedStats
from griductive.gui.puzzle_selector import PuzzleSelectorMenu, SelectorAction
from griductive.gui.transitions import (
    DEFAULT_TRANSITION_CONFIG,
    SceneTransition,
    TransitionConfig,
    TransitionDirection,
    TransitionFrame,
    TransitionPhase,
    TransitionStyle,
)
from griductive.gui.verdict_panel import VerdictFeedback, VerdictPanel

__all__ = [
    "AvatarProfile",
    "AvatarRenderer",
    "BoardRenderer",
    "ControlsBar",
    "DEFAULT_TRANSITION_CONFIG",
    "FallbackStrategy",
    "Gender",
    "GenderPredictor",
    "GriductiveApp",
    "MENU_MUSIC_PATH",
    "MenuAction",
    "MenuMusicController",
    "ModalOverlay",
    "OverlayKind",
    "PuzzleOption",
    "PuzzleSelectorMenu",
    "SceneTransition",
    "ScreenMode",
    "SelectorAction",
    "SolvedStats",
    "StartMenu",
    "TransitionConfig",
    "TransitionDirection",
    "TransitionFrame",
    "TransitionPhase",
    "TransitionStyle",
    "VerdictFeedback",
    "VerdictPanel",
    "clear_avatar_cache",
    "default_intro_state_path",
    "draw_avatar",
    "format_clue_text",
    "generate_avatar_profile",
    "launch_gui",
    "load_intro_seen",
    "predict_gender",
    "render_avatar_surface",
    "save_intro_seen",
]
