"""Direct semantic evaluators for the clue templates (issue #17, ADR-004)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from griductive.core.contracts import Cell, Clue, Status
from griductive.logic.varmap import validate_k

ClueEvaluator = Callable[[Clue, Mapping[Cell, Status]], bool]


def _status(assignment: Mapping[Cell, Status], cell: Cell) -> Status:
    try:
        status = assignment[cell]
    except KeyError as exc:
        raise ValueError(f"assignment is missing cell {cell!r}") from exc
    if status not in ("criminal", "innocent"):
        raise ValueError(f"status for {cell!r} must be 'criminal' or 'innocent', got {status!r}")
    return status


def _eval_fact(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if len(clue.region_cells) != 1:
        raise ValueError(f"FACT requires exactly one region cell, got {len(clue.region_cells)}")
    if clue.status not in ("criminal", "innocent"):
        raise ValueError(f"FACT requires status criminal/innocent, got {clue.status!r}")
    return _status(assignment, clue.region_cells[0]) == clue.status


def _eval_same(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if len(clue.region_cells) != 2:
        raise ValueError(f"SAME requires exactly two region cells, got {len(clue.region_cells)}")
    a, b = clue.region_cells
    return _status(assignment, a) == _status(assignment, b)


def _eval_different(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if len(clue.region_cells) != 2:
        raise ValueError(
            f"DIFFERENT requires exactly two region cells, got {len(clue.region_cells)}"
        )
    a, b = clue.region_cells
    return _status(assignment, a) != _status(assignment, b)


def _criminal_count(clue: Clue, assignment: Mapping[Cell, Status]) -> int:
    return sum(_status(assignment, cell) == "criminal" for cell in clue.region_cells)


def _eval_exactly(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if clue.k is None:
        raise ValueError("EXACTLY requires k")
    validate_k(clue.k, len(clue.region_cells))
    return _criminal_count(clue, assignment) == clue.k


def _eval_at_least(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if clue.k is None:
        raise ValueError("AT_LEAST requires k")
    validate_k(clue.k, len(clue.region_cells))
    return _criminal_count(clue, assignment) >= clue.k


def _eval_at_most(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    if clue.k is None:
        raise ValueError("AT_MOST requires k")
    validate_k(clue.k, len(clue.region_cells))
    return _criminal_count(clue, assignment) <= clue.k


def _resolved_cells(clue: Clue, field: str) -> tuple[Cell, ...]:
    for key in (f"{field}_cells", field):
        value = clue.payload.get(key)
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(value)
    raise ValueError(f"count comparison requires resolved {field}_cells in the clue payload")


def _eval_count_compare(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    left_cells = _resolved_cells(clue, "left")
    right_cells = _resolved_cells(clue, "right")
    left_count = sum(_status(assignment, cell) == "criminal" for cell in left_cells)
    right_count = sum(_status(assignment, cell) == "criminal" for cell in right_cells)
    return left_count == right_count


def _counting_branch(clue: Clue, field: str) -> tuple[str, int]:
    branch = clue.payload.get(field)
    if not isinstance(branch, Mapping):
        raise ValueError(f"compound requires a {field!r} branch mapping in the clue payload")
    kind = branch.get("type")
    if kind not in ("exactly", "at_least", "at_most"):
        raise ValueError(
            f"compound {field!r} must be a counting clue, got {kind!r}"
        )
    k = branch.get("k")
    if isinstance(k, bool) or not isinstance(k, int):
        raise ValueError(f"compound {field!r} requires an integer k")
    return kind, k


def _eval_compound(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    guard_cells = _resolved_cells(clue, "guard")
    if len(guard_cells) != 1:
        raise ValueError(f"COMPOUND requires exactly one guard cell, got {len(guard_cells)}")
    body_cells = _resolved_cells(clue, "body")
    guard_status = _status(assignment, guard_cells[0])
    field = "if_criminal" if guard_status == "criminal" else "if_innocent"
    kind, k = _counting_branch(clue, field)
    validate_k(k, len(body_cells))
    body_count = sum(_status(assignment, cell) == "criminal" for cell in body_cells)

    if kind == "exactly":
        return body_count == k
    if kind == "at_least":
        return body_count >= k
    return body_count <= k


EVALUATORS: dict[str, ClueEvaluator] = {
    "fact": _eval_fact,
    "same": _eval_same,
    "different": _eval_different,
    "exactly": _eval_exactly,
    "at_least": _eval_at_least,
    "at_most": _eval_at_most,
    "count_compare": _eval_count_compare,
    "compound": _eval_compound,
}


def evaluate_clue(clue: Clue, assignment: Mapping[Cell, Status]) -> bool:
    """Evaluate one core clue against a complete assignment."""
    try:
        evaluator = EVALUATORS[clue.kind]
    except KeyError as exc:
        raise ValueError(f"no semantic evaluator for clue kind {clue.kind!r}") from exc
    return evaluator(clue, assignment)
