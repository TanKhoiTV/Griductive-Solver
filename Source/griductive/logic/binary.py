"""Binary clue templates for the CNF encoder (issue #38)."""

from __future__ import annotations

from griductive.core.contracts import Clue, VarMap


def encode_fact(var_id: int, status: str) -> list[list[int]]:
    if status == "criminal":
        return [[var_id]]
    if status == "innocent":
        return [[-var_id]]
    raise ValueError(f"status must be 'criminal' or 'innocent', got {status!r}")


def encode_same(i: int, j: int) -> list[list[int]]:
    return [[-i, j], [-j, i]]


def encode_different(i: int, j: int) -> list[list[int]]:
    return [[i, j], [-i, -j]]


def encode_binary_clue(clue: Clue, var_map: VarMap) -> list[list[int]]:
    kind = clue.kind

    if kind == "fact":
        if len(clue.region_cells) != 1:
            raise ValueError("FACT requires exactly one region cell")
        if clue.status not in ("criminal", "innocent"):
            raise ValueError(f"FACT requires status criminal/innocent, got {clue.status!r}")
        var_id = var_map.primary[clue.region_cells[0]]
        return encode_fact(var_id, clue.status)

    if kind == "same":
        if len(clue.region_cells) != 2:
            raise ValueError("SAME requires exactly two region cells")
        i = var_map.primary[clue.region_cells[0]]
        j = var_map.primary[clue.region_cells[1]]
        return encode_same(i, j)

    if kind == "different":
        if len(clue.region_cells) != 2:
            raise ValueError("DIFFERENT requires exactly two region cells")
        i = var_map.primary[clue.region_cells[0]]
        j = var_map.primary[clue.region_cells[1]]
        return encode_different(i, j)

    raise ValueError(f"not a binary template: {kind!r}")
