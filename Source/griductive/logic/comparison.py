"""Regional count comparison extension for the CNF encoder (issue #40, ADR-004/ADR-010)."""

from __future__ import annotations

from itertools import combinations

from griductive.core.contracts import Cell, Clue, VarMap


def _resolved_cells(clue: Clue, field: str) -> tuple[Cell, ...]:
    """Return the loader-resolved cells for one side of a count comparison."""
    for key in (f"{field}_cells", field):
        value = clue.payload.get(key)
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(value)
    raise ValueError(
        f"count comparison requires resolved {field}_cells in the clue payload"
    )


def _encode_count_le(left_vars: list[int], right_vars: list[int]) -> list[list[int]]:
    """Encode ``sum(left) <= sum(right)`` without auxiliary variables.

    For disjoint Boolean regions, a violation has more true variables on the left than on the
    right. The clause schema forbids every such combination: for ``X ⊆ left`` and
    ``Y ⊆ right`` with ``|X| + |Y| > |right|``, emit
    ``(OR over x in X of not x) OR (OR over y in Y of y)``.
    """
    clauses: list[list[int]] = []
    left_size = len(left_vars)
    right_size = len(right_vars)
    for left_count in range(1, left_size + 1):
        for right_count in range(0, right_size + 1):
            if left_count + right_count <= right_size:
                continue
            for left_subset in combinations(left_vars, left_count):
                for right_subset in combinations(right_vars, right_count):
                    clause = [-var for var in left_subset] + [var for var in right_subset]
                    clauses.append(clause)
    return clauses


def encode_count_compare(clue: Clue, var_map: VarMap) -> list[list[int]]:
    """Encode ``count(left region) = count(right region)``.

    The shared cells of overlapping regions cancel before encoding, so the resulting CNF
    compares the two disjoint remainders. Equality is two inequalities, each using the direct
    combinatorial schema from ADR-005. No auxiliary variables are introduced.
    """
    if clue.kind != "count_compare":
        raise ValueError(f"not a count-comparison clue: {clue.kind!r}")

    left_cells = _resolved_cells(clue, "left")
    right_cells = _resolved_cells(clue, "right")

    right_set = set(right_cells)
    left_only_vars = [var_map.primary[cell] for cell in left_cells if cell not in right_set]
    left_set = set(left_cells)
    right_only_vars = [var_map.primary[cell] for cell in right_cells if cell not in left_set]

    # Validate that every resolved cell is a primary variable. build_var_map already did this,
    # but an explicit KeyError is clearer than a bare KeyError from var_map.primary.
    for cell in (*left_cells, *right_cells):
        if cell not in var_map.primary:
            raise ValueError(f"{cell!r} is not a primary variable in this puzzle")

    clauses: list[list[int]] = []
    clauses.extend(_encode_count_le(left_only_vars, right_only_vars))
    clauses.extend(_encode_count_le(right_only_vars, left_only_vars))
    return clauses