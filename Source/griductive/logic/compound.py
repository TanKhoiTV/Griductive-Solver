"""Compound clue extension for the CNF encoder (issue #41, ADR-004/ADR-010)."""

from __future__ import annotations

from collections.abc import Mapping

from griductive.core.contracts import Cell, Clue, VarMap
from griductive.logic.counting import encode_counting_clue


def _resolved_cells(clue: Clue, field: str) -> tuple[Cell, ...]:
    """Return the loader-resolved cells for the guard or the shared body region."""
    for key in (f"{field}_cells", field):
        value = clue.payload.get(key)
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(value)
    raise ValueError(f"compound requires resolved {field}_cells in the clue payload")


def _counting_branch(clue: Clue, field: str) -> tuple[str, int]:
    branch = clue.payload.get(field)
    if not isinstance(branch, Mapping):
        raise ValueError(f"compound requires a {field!r} branch mapping in the clue payload")
    kind = branch.get("type")
    if kind not in ("exactly", "at_least", "at_most"):
        raise ValueError(f"compound {field!r} must be a counting clue, got {kind!r}")
    k = branch.get("k")
    if isinstance(k, bool) or not isinstance(k, int):
        raise ValueError(f"compound {field!r} requires an integer k")
    return kind, k


def _widen(clause: list[int], guard_literal: int) -> list[int] | None:
    """Add one guard literal to a counting clause, or drop a tautology.

    A clause that already contains the guard literal is unchanged. A clause that contains its
    negation becomes a tautology and is omitted.
    """
    if -guard_literal in clause:
        return None
    if guard_literal in clause:
        return clause
    return [*clause, guard_literal]


def encode_compound(clue: Clue, var_map: VarMap) -> list[list[int]]:
    """Encode ``(guard -> C_criminal) and (not guard -> C_innocent)`` as CNF.

    Each branch is a counting constraint over the shared body region. Implication distributes
    over the conjunction of clauses that encode that constraint, so the guard literal merely
    widens every branch clause. No auxiliary variables are introduced. When the guard belongs
    to the body region, a widened clause can become a tautology; those clauses are dropped.
    """
    if clue.kind != "compound":
        raise ValueError(f"not a compound clue: {clue.kind!r}")

    guard_cells = _resolved_cells(clue, "guard")
    if len(guard_cells) != 1:
        raise ValueError(f"COMPOUND requires exactly one guard cell, got {len(guard_cells)}")
    body_cells = _resolved_cells(clue, "body")
    if not body_cells:
        raise ValueError("COMPOUND requires a non-empty body region")

    for cell in (*guard_cells, *body_cells):
        if cell not in var_map.primary:
            raise ValueError(f"{cell!r} is not a primary variable in this puzzle")
    guard_var = var_map.primary[guard_cells[0]]

    clauses: list[list[int]] = []
    for field, guard_literal in (
        ("if_criminal", -guard_var),
        ("if_innocent", guard_var),
    ):
        kind, k = _counting_branch(clue, field)
        branch = Clue(
            id=clue.id,
            kind=kind,
            region_cells=body_cells,
            k=k,
        )
        for clause in encode_counting_clue(branch, var_map):
            widened = _widen(clause, guard_literal)
            if widened is not None:
                clauses.append(widened)
    return clauses
