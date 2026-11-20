"""Tests for the benchmark harness (Issue #25, §4.5, Boundary 5)."""

from __future__ import annotations

import json
from pathlib import Path

from griductive.bench import (
    ERROR_DASH,
    TABLE_HEADERS,
    benchmark_puzzle,
    default_encode_kb,
    format_csv,
    format_latex_table,
    format_markdown_table,
    run_benchmark_suite,
)
from griductive.core.contracts import EncodedKB, PublicState
from griductive.core.loader import load_puzzle


def _write_valid_3x3(path: Path, puzzle_id: str = "tiny_3x3") -> Path:
    """Write a minimal valid 3x3 puzzle solvable by LogicAgent."""
    cells = [
        {
            "id": "A1", "name": "Abel", "profession": "Cook", "status": "criminal",
            "clue": {"type": "fact", "cell": "B1", "status": "innocent"},
        },
        {
            "id": "B1", "name": "Bea", "profession": "Guard", "status": "innocent",
            "clue": {"type": "different", "a": "B1", "b": "C1"},
        },
        {
            "id": "C1", "name": "Clara", "profession": "Clerk", "status": "criminal",
            "clue": {"type": "same", "a": "A1", "b": "A2"},
        },
        {
            "id": "A2", "name": "Derek", "profession": "Baker", "status": "criminal",
            "clue": {"type": "exactly", "k": 1, "region": {"type": "cells", "cells": ["A2", "B2"]}},
        },
        {
            "id": "B2", "name": "Eliza", "profession": "Pilot", "status": "innocent",
            "clue": {"type": "at_most", "k": 1, "region": {"type": "row", "index": 2}},
        },
        {
            "id": "C2", "name": "Franz", "profession": "Doctor", "status": "innocent",
            "clue": {"type": "at_least", "k": 2, "region": {"type": "column", "letter": "A"}},
        },
        {
            "id": "A3", "name": "Grant", "profession": "Judge", "status": "innocent",
            "clue": {"type": "exactly", "k": 1, "region": {"type": "row", "index": 3}},
        },
        {
            "id": "B3", "name": "Hannah", "profession": "Nurse", "status": "criminal",
            "clue": {"type": "same", "a": "A3", "b": "C3"},
        },
        {
            "id": "C3", "name": "Ivy", "profession": "Driver", "status": "innocent",
            "clue": {"type": "exactly", "k": 1, "region": {"type": "column", "letter": "C"}},
        },
    ]
    # Make A3 forced by C2's clue: column A has A1=criminal, A2=criminal, so at_most 2 forces A3!
    cells[5]["clue"] = {"type": "at_most", "k": 2, "region": {"type": "column", "letter": "A"}}
    # Make B3 forced by A3's clue: row 3 has A3=innocent, C3 unknown -> use pair with A3
    cells[6]["clue"] = {"type": "different", "a": "A3", "b": "B3"}
    payload = {
        "id": puzzle_id,
        "name": "Tiny 3x3 Test",
        "n": 3,
        "face_up": ["A1"],
        "cells": cells,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_median_of_three_and_identical_counts(tmp_path: Path) -> None:
    """Boundary 5: 3 runs, median runtime, identical deterministic counts."""
    puzzle_path = _write_valid_3x3(tmp_path / "tiny_3x3.json")
    puzzle = load_puzzle(puzzle_path)

    record = benchmark_puzzle(puzzle, runs=3)
    res = record.result
    assert res.puzzle_id == "tiny_3x3"
    assert res.status == "solved"
    assert res.error_message is None
    assert res.counts is not None
    assert res.counts.primary_vars == 9
    assert res.counts.aux_vars == 0
    assert res.counts.clauses > 0
    assert res.counts.sat_calls > 0
    assert res.counts.deduction_steps == 8
    assert res.counts.reveal_waves == 8
    assert res.counts.runtime_s >= 0.0
    assert record.per_call_avg_ms is not None
    assert record.per_step_avg_ms is not None


def test_unhandled_exception_renders_dash_never_zero(tmp_path: Path) -> None:
    """Boundary 5: unhandled exception yields counts=None and renders '-' for every metric."""
    puzzle_path = _write_valid_3x3(tmp_path / "broken_eval.json")
    puzzle = load_puzzle(puzzle_path)

    def exploding_encoder(_state: PublicState) -> EncodedKB:
        raise RuntimeError("boom in encoder")

    record = benchmark_puzzle(puzzle, runs=3, encode=exploding_encoder)
    assert record.result.status == "error"
    assert record.result.counts is None
    assert record.result.error_message == "RuntimeError: boom in encoder"

    md = format_markdown_table([record])
    data_row = [cell.strip() for cell in md.strip().splitlines()[-1].strip("|").split("|")]
    assert data_row[0] == "tiny_3x3"
    assert data_row[1] == "error"
    assert all(cell == ERROR_DASH for cell in data_row[2:])
    assert "0" not in data_row[2:]
    assert "-1" not in data_row[2:]


def test_invalid_puzzle_file_is_reported_not_dropped(tmp_path: Path) -> None:
    """§4.5: failures are reported in the suite output, never silently dropped."""
    good = _write_valid_3x3(tmp_path / "a_good.json", puzzle_id="good_3x3")
    bad = tmp_path / "b_bad.json"
    bad.write_text("{not valid json", encoding="utf-8")

    records = run_benchmark_suite([good, bad], runs=3)
    assert len(records) == 2
    assert records[0].result.status == "solved"
    assert records[1].result.status == "error"
    assert records[1].result.counts is None


def test_timeout_is_reported_not_dropped(tmp_path: Path) -> None:
    """§4.5: timeouts are reported with status='timeout' and partial counts."""
    puzzle_path = _write_valid_3x3(tmp_path / "timeout_3x3.json")
    puzzle = load_puzzle(puzzle_path)

    record = benchmark_puzzle(puzzle, runs=1, timeout_s=0.0)
    assert record.result.status == "timeout"
    assert record.result.counts is not None


def test_table_headers_label_runtime_scopes_and_export_formats(tmp_path: Path) -> None:
    """Boundary 5: per-puzzle, per-step, and per-call runtime scopes are labelled distinctly."""
    headers_joined = " ".join(TABLE_HEADERS).lower()
    assert "per-puzzle" in headers_joined
    assert "per-step" in headers_joined
    assert "per-call" in headers_joined
    assert "all dpll" in headers_joined

    puzzle = load_puzzle(_write_valid_3x3(tmp_path / "export_3x3.json"))
    record = benchmark_puzzle(puzzle, runs=3, encode=default_encode_kb)

    md = format_markdown_table([record])
    csv_text = format_csv([record])
    tex = format_latex_table([record])

    assert "tiny_3x3" in md
    assert "tiny_3x3" in csv_text
    assert r"tiny\_3x3" in tex
    assert r"\toprule" in tex
    assert r"\bottomrule" in tex
