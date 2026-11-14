"""Playable interface. Coarse calls into the engine and the agent only (role B)."""

from __future__ import annotations

from griductive.gui.app import GriductiveApp, launch_gui
from griductive.gui.board import BoardRenderer
from griductive.gui.clue_view import format_clue_text
from griductive.gui.controls import ControlsBar
from griductive.gui.verdict_panel import VerdictFeedback, VerdictPanel

__all__ = [
    "BoardRenderer",
    "ControlsBar",
    "GriductiveApp",
    "VerdictFeedback",
    "VerdictPanel",
    "format_clue_text",
    "launch_gui",
]
