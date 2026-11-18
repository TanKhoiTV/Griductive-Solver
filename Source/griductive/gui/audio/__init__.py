"""Menu-only looping background music controller for Griductive Solver (Boundary 4).

Plays ``Everything Is Here It Can Be Said That Nothing Is Here Too.mp3`` strictly while
the Start Menu (``screen_mode == "menu"``) is active, looping seamlessly (``loops=-1``)
with subtle fade-in/fade-out transitions and full resilience in headless / no-audio
environments.

Maintains strict Boundary 4 isolation (zero imports from ``griductive.logic``).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pygame

AUDIO_DIR: Path = Path(__file__).resolve().parent
MENU_MUSIC_FILENAME: str = "Everything Is Here It Can Be Said That Nothing Is Here Too.mp3"
MENU_MUSIC_PATH: Path = AUDIO_DIR / "music" / MENU_MUSIC_FILENAME

DEFAULT_MENU_MUSIC_VOLUME: float = 0.40
DEFAULT_FADE_IN_MS: int = 600
DEFAULT_FADE_OUT_MS: int = 350


class MenuMusicController:
    """Controls looping background music strictly scoped to the Start Menu screen."""

    def __init__(
        self,
        track_path: Path | None = None,
        *,
        volume: float = DEFAULT_MENU_MUSIC_VOLUME,
        fade_in_ms: int = DEFAULT_FADE_IN_MS,
        fade_out_ms: int = DEFAULT_FADE_OUT_MS,
        enabled: bool | None = None,
        mixer_backend: Any | None = None,
    ) -> None:
        """Initialises the menu music controller without touching hardware until playback starts.

        Args:
            track_path: Optional override path to the menu music file.
            volume: Normalized playback volume clamped to ``[0.0, 1.0]``.
            fade_in_ms: Smooth fade-in duration in milliseconds when entering the Start Menu.
            fade_out_ms: Smooth fade-out duration in milliseconds when leaving the Start Menu.
            enabled: Explicit enable/disable flag. Defaults to ``False`` under headless
                ``SDL_VIDEODRIVER=dummy`` test runs unless a custom ``mixer_backend`` is given.
            mixer_backend: Optional pygame.mixer-compatible backend for deterministic testing.
        """
        self.track_path: Path = Path(track_path) if track_path is not None else MENU_MUSIC_PATH
        self._volume: float = max(0.0, min(1.0, float(volume)))
        self._fade_in_ms: int = max(0, int(fade_in_ms))
        self._fade_out_ms: int = max(0, int(fade_out_ms))
        self._mixer: Any = mixer_backend if mixer_backend is not None else pygame.mixer

        if enabled is None:
            is_headless_dummy = os.environ.get("SDL_VIDEODRIVER") == "dummy"
            self._enabled: bool = (not is_headless_dummy) or (mixer_backend is not None)
        else:
            self._enabled = bool(enabled)

        self._is_playing: bool = False
        self._audio_available: bool = False

    @property
    def enabled(self) -> bool:
        """Returns True when audio playback is enabled for this controller."""
        return self._enabled

    @property
    def is_playing(self) -> bool:
        """Returns True while menu background music is actively looping."""
        return self._is_playing

    @property
    def volume(self) -> float:
        """Current normalized playback volume in ``[0.0, 1.0]``."""
        return self._volume

    @property
    def audio_available(self) -> bool:
        """Returns True when the audio mixer initialised cleanly."""
        return self._audio_available

    def _ensure_mixer(self) -> bool:
        """Lazily initialises the Pygame audio mixer, returning False on headless/device errors."""
        if not self._enabled:
            return False
        try:
            if not self._mixer.get_init():
                self._mixer.init()
            self._audio_available = bool(self._mixer.get_init())
        except (pygame.error, RuntimeError, OSError):
            self._audio_available = False
        return self._audio_available

    def set_volume(self, volume: float) -> None:
        """Updates normalized playback volume in ``[0.0, 1.0]``."""
        self._volume = max(0.0, min(1.0, float(volume)))
        if self._audio_available:
            try:
                self._mixer.music.set_volume(self._volume)
            except (pygame.error, RuntimeError):
                pass

    def start(self) -> bool:
        """Starts infinite looping playback (``loops=-1``) of the Start Menu track."""
        if self._is_playing:
            return True
        if not self._enabled or not self.track_path.is_file():
            return False
        if not self._ensure_mixer():
            return False

        try:
            self._mixer.music.load(str(self.track_path))
            self._mixer.music.set_volume(self._volume)
            self._mixer.music.play(loops=-1, fade_ms=self._fade_in_ms)
            self._is_playing = True
        except (pygame.error, RuntimeError, OSError):
            self._is_playing = False
        return self._is_playing

    def stop(self, *, fade: bool = True) -> None:
        """Stops Start Menu music (with optional smooth fade-out)."""
        if not self._is_playing:
            return
        self._is_playing = False
        if not self._audio_available:
            return
        try:
            if fade and self._fade_out_ms > 0:
                self._mixer.music.fadeout(self._fade_out_ms)
            else:
                self._mixer.music.stop()
        except (pygame.error, RuntimeError):
            pass

    def sync_screen_mode(self, screen_mode: str) -> None:
        """Plays looping music strictly when ``screen_mode == 'menu'`` and stops otherwise."""
        if screen_mode == "menu":
            self.start()
        else:
            self.stop(fade=True)

    def shutdown(self) -> None:
        """Immediately halts playback cleanly prior to shutting down Pygame."""
        self.stop(fade=False)


__all__ = [
    "AUDIO_DIR",
    "DEFAULT_FADE_IN_MS",
    "DEFAULT_FADE_OUT_MS",
    "DEFAULT_MENU_MUSIC_VOLUME",
    "MENU_MUSIC_FILENAME",
    "MENU_MUSIC_PATH",
    "MenuMusicController",
]
