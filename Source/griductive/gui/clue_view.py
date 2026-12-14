"""Formatting and display helpers for revealed clues on the GUI (Boundary 4)."""

from __future__ import annotations

from collections.abc import Mapping

import pygame

from griductive.core.contracts import Clue

_OPERATOR_PREFIXES = (
    "FACT:",
    "SAME STATUS",
    "DIFFERENT",
    "EXACTLY ",
    "AT LEAST ",
    "AT MOST ",
    "COUNT COMPARE:",
    "COMPOUND:",
)


def _region_label(raw: object, resolved: object) -> str:
    """Describe a clue region as compact uppercase text (row/column/cells)."""
    if isinstance(raw, Mapping):
        kind = raw.get("type")
        if kind == "row":
            return f"ROW {raw.get('index')}"
        if kind == "column":
            return f"COL {raw.get('letter')}"
        if kind == "neighbors":
            return f"AROUND {raw.get('cell')}"
        if kind == "cells":
            entries = raw.get("cells")
            if isinstance(entries, (list, tuple)) and entries:
                shown = [str(cell) for cell in entries[:3]]
                suffix = "..." if len(entries) > 3 else ""
                return ", ".join(shown) + suffix
    if isinstance(resolved, (list, tuple)) and resolved:
        if len(resolved) == 1:
            return str(resolved[0])
        return f"{len(resolved)} CELLS"
    return "REGION"


def _branch_symbol(branch: object) -> str:
    """Compress one compound branch to a comparison symbol, e.g. ``>=2``."""
    if isinstance(branch, Mapping):
        kind = branch.get("type")
        k = branch.get("k")
        symbols = {"exactly": "=", "at_least": ">=", "at_most": "<="}
        if isinstance(kind, str) and kind in symbols and isinstance(k, int):
            return f"{symbols[kind]}{k}"
    return "?"


def format_clue_text(clue: Clue) -> list[str]:
    """Formats a Clue dataclass into concise multi-line display strings.

    Args:
        clue: Revealed Clue instance from PublicState.

    Returns:
        List of strings to render line-by-line on the card surface.
    """
    kind = clue.kind.lower()

    if kind == "fact":
        cell_id = clue.region_cells[0] if clue.region_cells else clue.id
        status_str = (clue.status or "unknown").upper()
        return ["FACT:", f"{cell_id} is {status_str}"]

    if kind == "same":
        if len(clue.region_cells) >= 2:
            return ["SAME STATUS:", f"{clue.region_cells[0]} & {clue.region_cells[1]}"]
        return ["SAME STATUS"]

    if kind == "different":
        if len(clue.region_cells) >= 2:
            return ["DIFFERENT:", f"{clue.region_cells[0]} != {clue.region_cells[1]}"]
        return ["DIFFERENT"]

    if kind in ("exactly", "at_least", "at_most"):
        op_label = {
            "exactly": "EXACTLY",
            "at_least": "AT LEAST",
            "at_most": "AT MOST",
        }[kind]
        k_val = clue.k if clue.k is not None else "?"
        region_len = len(clue.region_cells)
        return [
            f"{op_label} {k_val}",
            f"in {region_len} cells",
        ]

    # Custom bonus extensions (ADR-004)
    if kind == "count_compare":
        left = _region_label(clue.payload.get("left"), clue.payload.get("left_cells"))
        right = _region_label(clue.payload.get("right"), clue.payload.get("right_cells"))
        return ["COUNT COMPARE:", f"{left} = {right}"]

    if kind == "compound":
        guard = _region_label(clue.payload.get("guard"), clue.payload.get("guard_cells"))
        body = _region_label(clue.payload.get("body"), clue.payload.get("body_cells"))
        criminal = _branch_symbol(clue.payload.get("if_criminal"))
        innocent = _branch_symbol(clue.payload.get("if_innocent"))
        # Both branches share one compact line so a short 5x5 clue box never hides
        # the innocent branch behind wrapping. The body follows only when space allows.
        return [
            "COMPOUND:",
            f"{guard} CRIM{criminal} INN{innocent}",
            f"in {body}",
        ]

    header = kind.replace("_", " ").upper()
    if clue.payload:
        details = ", ".join(f"{k}={v}" for k, v in list(clue.payload.items())[:2])
        return [header, details]
    return [header]


def is_operator_line(line: str, line_index: int) -> bool:
    """Returns True if a formatted clue line should receive Electric Cyan operator emphasis."""
    if line_index == 0:
        return True
    upper = line.strip().upper()
    return any(upper.startswith(prefix) for prefix in _OPERATOR_PREFIXES)


def wrap_clue_lines(
    lines: list[str],
    font: pygame.font.Font,
    max_width: int,
    max_lines: int = 4,
) -> list[tuple[str, bool]]:
    """Word-wraps formatted clue lines to fit a card's recessed terminal clue box.

    Args:
        lines: Output from ``format_clue_text(clue)``.
        font: Pygame font used to measure rendered width.
        max_width: Maximum available line width in pixels.
        max_lines: Maximum number of wrapped lines to emit.

    Returns:
        List of ``(text, is_operator)`` tuples ready for line-by-line rendering.
    """
    if max_width <= 8 or max_lines <= 0:
        return []

    wrapped: list[tuple[str, bool]] = []
    for idx, raw_line in enumerate(lines):
        op_flag = is_operator_line(raw_line, idx)
        if font.size(raw_line)[0] <= max_width:
            wrapped.append((raw_line, op_flag))
            continue

        words = raw_line.split()
        if not words:
            continue

        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                wrapped.append((current, op_flag))
                current = word
        wrapped.append((current, op_flag))

    if len(wrapped) <= max_lines:
        return wrapped

    trimmed = wrapped[:max_lines]
    last_text, last_op = trimmed[-1]
    ellipsis = "..."
    while last_text and font.size(f"{last_text}{ellipsis}")[0] > max_width:
        last_text = last_text[:-1]
    trimmed[-1] = (f"{last_text}{ellipsis}" if last_text else ellipsis, last_op)
    return trimmed
