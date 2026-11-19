"""Deterministic variable map and region resolution for the CNF encoder (issue #37).

This module owns two things every other encoder piece depends on:

* the mapping from characters to primary propositional variables (§3.1), which must
  be total and deterministic so that solver metrics are reproducible (§4.5), and
* the resolution of a region spelling into the tuple of cells it contains
  (ADR-003), in row-major order, so the encoder and the GUI share one reading.

Nothing here reads the hidden solution: it works from ``CellInfo`` and region
spellings only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from griductive.core.contracts import Cell, CellInfo, VarMap, primary_order, row_major_order

#: Column letters, in the order §2.1 letters the grid.
COLUMNS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def neighbors(cell: Cell, n: int) -> tuple[Cell, ...]:
    """The cells touching ``cell`` horizontally, vertically or diagonally.

    The cell itself is excluded (§2.1), so an interior cell has eight neighbours,
    an edge cell five and a corner three. The result is in row-major order.
    """
    if n < 1 or n > len(COLUMNS):
        raise ValueError(f"grid size must be 1..{len(COLUMNS)}, got {n}")
    if len(cell) < 2 or cell[0] not in COLUMNS[:n]:
        raise ValueError(f"{cell!r} is not a cell of a {n}x{n} grid")
    try:
        row = int(cell[1:])
    except ValueError as exc:
        raise ValueError(f"{cell!r} is not a cell of a {n}x{n} grid") from exc
    if not 1 <= row <= n:
        raise ValueError(f"{cell!r} is not a cell of a {n}x{n} grid")
    column = COLUMNS.index(cell[0])

    position = {c: i for i, c in enumerate(row_major_order(n))}
    around = [
        f"{COLUMNS[c]}{r}"
        for r in range(row - 1, row + 2)
        for c in range(column - 1, column + 2)
        if (c, r) != (column, row) and 0 <= c < n and 1 <= r <= n
    ]
    return tuple(sorted(around, key=position.__getitem__))


def resolve_region(
    region: Mapping[str, Any],
    *,
    n: int,
    position: Mapping[Cell, int],
) -> tuple[Cell, ...]:
    """Resolve one of ADR-003's four region spellings to its cells, row-major.

    ``position`` maps every cell of the ``n x n`` grid to its row-major index, so a
    referenced cell can be checked in O(1) and the result sorted deterministically.
    """
    if not isinstance(region, Mapping):
        raise ValueError(f"region must be a mapping, got {type(region).__name__}")
    kind = region.get("type")
    if not isinstance(kind, str):
        raise ValueError("region.type must be a string")

    if kind == "row":
        index = region.get("index")
        if not isinstance(index, int) or isinstance(index, bool):
            raise ValueError("region.index must be an integer")
        if not 1 <= index <= n:
            raise ValueError(f"region.index must be 1..{n}, got {index}")
        return tuple(f"{column}{index}" for column in COLUMNS[:n])

    if kind == "column":
        letter = region.get("letter")
        if not isinstance(letter, str):
            raise ValueError("region.letter must be a string")
        if letter not in COLUMNS[:n]:
            raise ValueError(f"region.letter must be one of {list(COLUMNS[:n])}, got {letter!r}")
        return tuple(f"{letter}{row}" for row in range(1, n + 1))

    if kind == "neighbors":
        cell = region.get("cell")
        if not isinstance(cell, str):
            raise ValueError("region.cell must be a string")
        if cell not in position:
            raise ValueError(f"region.cell {cell!r} is not a cell of this puzzle")
        return neighbors(cell, n)

    if kind == "cells":
        entries = region.get("cells")
        if not isinstance(entries, list):
            raise ValueError("region.cells must be a list")
        if not entries:
            raise ValueError("region.cells must contain at least one cell")
        resolved: list[Cell] = []
        for entry in entries:
            if not isinstance(entry, str):
                raise ValueError(f"region.cells entry must be a string, got {type(entry).__name__}")
            if entry not in position:
                raise ValueError(f"region.cells entry {entry!r} is not a cell of this puzzle")
            if entry in resolved:
                raise ValueError(f"duplicate cell {entry!r} in region")
            resolved.append(entry)
        return tuple(sorted(resolved, key=position.__getitem__))

    raise ValueError(
        f"unknown region type {kind!r}; expected row, column, neighbors or cells"
    )


def validate_k(k: object, region_size: int) -> None:
    """Validate a counting clue's ``k`` against its region size (§3.2).

    Raises ``ValueError`` unless ``0 <= k <= region_size``.
    """
    if isinstance(k, bool) or not isinstance(k, int):
        raise ValueError(f"k must be an integer, got {type(k).__name__}")
    if not 0 <= k <= region_size:
        raise ValueError(f"k must satisfy 0 <= k <= {region_size}, got {k}")


def build_var_map(cells: Iterable[CellInfo], aux_count: int = 0) -> VarMap:
    """Build the deterministic character-to-variable mapping (§3.1).

    Primary variables are 1-based and assigned in alphabetical display-name order
    (§2.1). Auxiliary variables start at ``aux_start`` and are counted separately.
    """
    ordered = primary_order(cells)
    primary = {cell: index + 1 for index, cell in enumerate(ordered)}
    n = len(primary)
    if aux_count < 0:
        raise ValueError(f"aux_count must be non-negative, got {aux_count}")
    return VarMap(primary=primary, aux_start=n + 1, total_vars=n + aux_count)
