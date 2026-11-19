"""Counting clue templates for the CNF encoder (issue #39, ADR-005)."""

from __future__ import annotations

from itertools import combinations

from griductive.core.contracts import Clue, VarMap
from griductive.logic.varmap import validate_k


def encode_at_most(k: int, region_vars: list[int] | tuple[int, ...]) -> list[list[int]]:
    n = len(region_vars)
    validate_k(k, n)
    if k >= n:
        return []
    clauses: list[list[int]] = []
    for subset in combinations(region_vars, k + 1):
        clauses.append([-var for var in subset])
    return clauses


def encode_at_least(k: int, region_vars: list[int] | tuple[int, ...]) -> list[list[int]]:
    n = len(region_vars)
    validate_k(k, n)
    if k <= 0:
        return []
    subset_size = n - k + 1
    if subset_size > n:
        return []
    clauses: list[list[int]] = []
    for subset in combinations(region_vars, subset_size):
        clauses.append(list(subset))
    return clauses


def encode_exactly(k: int, region_vars: list[int] | tuple[int, ...]) -> list[list[int]]:
    return encode_at_least(k, region_vars) + encode_at_most(k, region_vars)


def encode_counting_clue(clue: Clue, var_map: VarMap) -> list[list[int]]:
    kind = clue.kind
    if kind not in ("exactly", "at_least", "at_most"):
        raise ValueError(f"not a counting template: {kind!r}")
    if clue.k is None:
        raise ValueError(f"{kind} clue requires k")
    region_vars = [var_map.primary[cell] for cell in clue.region_cells]
    validate_k(clue.k, len(region_vars))

    if kind == "at_most":
        return encode_at_most(clue.k, region_vars)
    if kind == "at_least":
        return encode_at_least(clue.k, region_vars)
    return encode_exactly(clue.k, region_vars)
