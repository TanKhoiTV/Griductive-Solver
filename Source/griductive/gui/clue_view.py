"""Formatting and display helpers for revealed clues on the GUI."""

from __future__ import annotations

from griductive.core.contracts import Clue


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
    header = kind.replace("_", " ").upper()
    if clue.payload:
        details = ", ".join(f"{k}={v}" for k, v in list(clue.payload.items())[:2])
        return [header, details]
    return [header]
