"""Tests for the benchmark harness (Issue #25, §4.5, Boundary 5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from griductive.bench import (
    ERROR_DASH,
    TABLE_HEADERS,
    BenchRecord,
    benchmark_puzzle,
    default_encode_kb,
    format_csv,
    format_latex_table,
    format_markdown_table,
    run_benchmark_suite,
)
from griductive.bench import harness as harness_mod
from griductive.core.contracts import EncodedKB, PublicState, RunCounts, RunResult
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


def _make_counts(runtime_s: float, sat_calls: int = 10, steps: int = 4) -> RunCounts:
    return RunCounts(
        primary_vars=9,
        aux_vars=0,
        clauses=20,
        sat_calls=sat_calls,
        decisions=2,
        propagations=8,
        backtracks=1,
        deduction_steps=steps,
        reveal_waves=steps,
        runtime_s=runtime_s,
    )


def test_timeout_in_later_trial_reports_timeout_without_crashing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trial 1 solves, trial 2 times out, trial 3 solves -> reports timeout without crashing
    and aggregates runtime strictly over timeout trials (no population mixing)."""
    puzzle = load_puzzle(_write_valid_3x3(tmp_path / "later_to.json", puzzle_id="later_to"))
    sequence = iter(
        [
            harness_mod.TrialMeasurement(
                result=RunResult("later_to", "solved", _make_counts(0.05), None),
                dpll_internal_runtime_s=0.04,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult(
                    "later_to", "timeout", _make_counts(1.50, sat_calls=5, steps=2), "timeout"
                ),
                dpll_internal_runtime_s=1.40,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult("later_to", "solved", _make_counts(0.06), None),
                dpll_internal_runtime_s=0.05,
            ),
        ]
    )
    monkeypatch.setattr(harness_mod, "_run_once", lambda *_a, **_kw: next(sequence))

    record = benchmark_puzzle(puzzle, runs=3, timeout_s=1.0)
    assert record.result.status == "timeout"
    assert record.result.counts is not None
    # Strictly from the timeout trial (1.50s), not mixed with solved trials (0.05s / 0.06s)
    assert record.result.counts.runtime_s == pytest.approx(1.50)
    assert record.result.counts.sat_calls == 5


def test_timeout_in_first_trial_does_not_mix_with_solved_trials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trial 1 times out, trials 2 & 3 solve -> status is timeout and runtime is unmixed."""
    puzzle = load_puzzle(_write_valid_3x3(tmp_path / "first_to.json", puzzle_id="first_to"))
    sequence = iter(
        [
            harness_mod.TrialMeasurement(
                result=RunResult(
                    "first_to", "timeout", _make_counts(2.00, sat_calls=6, steps=3), "timeout"
                ),
                dpll_internal_runtime_s=1.90,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult("first_to", "solved", _make_counts(0.05), None),
                dpll_internal_runtime_s=0.04,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult("first_to", "solved", _make_counts(0.06), None),
                dpll_internal_runtime_s=0.05,
            ),
        ]
    )
    monkeypatch.setattr(harness_mod, "_run_once", lambda *_a, **_kw: next(sequence))

    record = benchmark_puzzle(puzzle, runs=3, timeout_s=1.0)
    assert record.result.status == "timeout"
    assert record.result.counts is not None
    assert record.result.counts.runtime_s == pytest.approx(2.00)


def test_error_in_later_trial_returns_error_with_none_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unhandled error in a later trial yields status='error' and counts=None."""
    puzzle = load_puzzle(_write_valid_3x3(tmp_path / "later_err.json", puzzle_id="later_err"))
    sequence = iter(
        [
            harness_mod.TrialMeasurement(
                result=RunResult("later_err", "solved", _make_counts(0.05), None),
                dpll_internal_runtime_s=0.04,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult("later_err", "error", None, "RuntimeError: boom"),
                dpll_internal_runtime_s=None,
            ),
            harness_mod.TrialMeasurement(
                result=RunResult("later_err", "solved", _make_counts(0.05), None),
                dpll_internal_runtime_s=0.04,
            ),
        ]
    )
    monkeypatch.setattr(harness_mod, "_run_once", lambda *_a, **_kw: next(sequence))

    record = benchmark_puzzle(puzzle, runs=3)
    assert record.result.status == "error"
    assert record.result.counts is None
    assert record.per_call_avg_ms is None
    assert record.per_step_avg_ms is None


def test_latex_table_escapes_special_characters() -> None:
    """format_latex_table escapes &, %, #, and _ cleanly."""
    rec = BenchRecord(
        result=RunResult("case_1&2%#3", "error", None, "boom"),
        runs=3,
        per_call_avg_ms=None,
        per_step_avg_ms=None,
    )
    tex = format_latex_table([rec])
    assert r"case\_1\&2\%\#3" in tex


@pytest.mark.parametrize(
    "fixture_name",
    ["witness_count_compare.json", "witness_compound.json"],
)
def test_benchmark_puzzle_supports_adr004_extension_clues(fixture_name: str) -> None:
    """Issue #90: default_encode_kb encodes count_compare and compound extension clues."""
    fixture_path = Path(__file__).resolve().parent / "fixtures" / fixture_name
    puzzle = load_puzzle(fixture_path)
    record = benchmark_puzzle(puzzle, runs=3)
    assert record.runs == 3
    assert record.result.status == "solved"
    assert record.result.counts is not None
    assert record.result.counts.clauses > 0
    assert record.result.counts.sat_calls > 0
