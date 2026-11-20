"""Plain-data export of the frozen deduction records (Boundary 3, issue #44)."""

from collections.abc import Iterable, Mapping

from griductive.core.contracts import Clue, DeductionStep


def _plain(value: object) -> object:
    """Copy extension payloads into JSON-compatible containers without sharing state."""
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("Clue payload keys must be strings")
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"Clue payload is not plain data: {type(value).__name__}")


def _clue_to_dict(clue: Clue) -> dict[str, object]:
    return {
        "id": clue.id,
        "kind": clue.kind,
        "region_cells": list(clue.region_cells),
        "status": clue.status,
        "k": clue.k,
        "payload": _plain(clue.payload),
    }


def step_to_dict(step: DeductionStep) -> dict[str, object]:
    """Serialize a step with pre-verdict KB counts and the accepted reveal, if any."""
    return {
        "step": step.step,
        "active_clue_ids": list(step.active_clue_ids),
        "sat_queries": [
            {"cell": query.cell, "assumed": query.assumed, "result": query.result}
            for query in step.sat_queries
        ],
        "verdict": (
            {"cell": step.verdict[0], "status": step.verdict[1]}
            if step.verdict is not None else None
        ),
        "newly_revealed_clue": (
            _clue_to_dict(step.newly_revealed_clue)
            if step.newly_revealed_clue is not None else None
        ),
        "kb_counts": {
            "primary_vars": step.kb_counts.primary_vars,
            "aux_vars": step.kb_counts.aux_vars,
            "clause_count": step.kb_counts.clause_count,
        },
    }


def trace_to_dicts(steps: Iterable[DeductionStep]) -> list[dict[str, object]]:
    """Export ordered records using the same schema as the per-step GUI callback."""
    return [step_to_dict(step) for step in steps]
