"""Benchmark harness for Griductive Solver (Issue #25, §4.5, Boundary 5).

Protocol (Boundary 5):
- Puzzle loading is excluded from the measured solve window.
- Each puzzle is solved ``runs=3`` times; deterministic counts are asserted identical across
  all runs, and ``runtime_s`` takes the median across runs.
- Every DPLL invocation (including entailment checks in both the Agent and Engine oracle)
  counts as one SAT call, and this definition is labelled in table headers.
- Runtime scopes are labelled distinctly: per-puzzle (wall-clock median), per-step, and
  per-call (DPLL's internal SatStats clock).
- Per-puzzle ``timeout_s`` is a **cooperative timeout** checked before and after each DPLL
  invocation; a single long DPLL call may exceed the budget before control returns.
- Failures and timeouts are reported, never dropped. If any trial times out (regardless of
  run order), the puzzle is reported as ``status="timeout"`` with runtime aggregated strictly
  over the timeout trials (never mixing solved and timeout populations). An unhandled
  exception in any trial yields ``RunResult(status="error", counts=None, ...)`` and renders
  ``-`` for every metric cell, never ``0`` or ``-1``.
"""

from __future__ import annotations

import argparse
import csv
import io
import statistics
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from griductive.core.contracts import (
    Cell,
    DeductionStep,
    EncodedKB,
    PublicState,
    RunCounts,
    RunResult,
    RunStatus,
    SATResult,
    Status,
)
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.core.puzzle import Puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.comparison import encode_count_compare
from griductive.logic.compound import encode_compound
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve as dpll_solve
from griductive.logic.varmap import build_var_map

VariableOrder = Literal["lowest_index", "static_frequency"]
EncodeFn = Callable[[PublicState], EncodedKB]

#: Placeholder rendered for every metric column when a run ends in an unhandled error (B5).
ERROR_DASH = "-"


class _SolveTimeoutError(Exception):
    """Internal signal raised when a single puzzle run exceeds ``timeout_s``."""


@dataclass(frozen=True)
class TrialMeasurement:
    """Single-run measurement carrying both the frozen RunResult and per-call DPLL clock."""

    result: RunResult
    dpll_internal_runtime_s: float | None


@dataclass(frozen=True)
class BenchRecord:
    """Aggregated median-of-N benchmark record for one puzzle (Boundary 5)."""

    result: RunResult
    runs: int
    per_call_avg_ms: float | None
    per_step_avg_ms: float | None


def default_encode_kb(state: PublicState) -> EncodedKB:
    """Encode ``PublicState`` into CNF using core and ADR-004 extension templates (§4.2)."""
    var_map = build_var_map(state.cells)
    clauses: list[tuple[int, ...]] = []

    for card in state.revealed:
        clue = card.clue
        if clue.kind in ("fact", "same", "different"):
            encoded = encode_binary_clue(clue, var_map)
        elif clue.kind in ("exactly", "at_least", "at_most"):
            encoded = encode_counting_clue(clue, var_map)
        elif clue.kind == "count_compare":
            encoded = encode_count_compare(clue, var_map)
        elif clue.kind == "compound":
            encoded = encode_compound(clue, var_map)
        else:
            raise ValueError(f"unsupported clue kind in benchmark encoder: {clue.kind!r}")
        clauses.extend(tuple(c) for c in encoded)

    for cell, status in state.proved:
        var = var_map.primary[cell]
        clauses.append((var,) if status == "criminal" else (-var,))

    primary_vars = len(var_map.primary)
    aux_vars = var_map.total_vars - primary_vars
    return EncodedKB(
        var_map=var_map,
        clauses=tuple(clauses),
        primary_vars=primary_vars,
        aux_vars=aux_vars,
        clause_count=len(clauses),
    )


class _InstrumentedSolver:
    """Wraps DPLL to count every SAT invocation and enforce per-puzzle timeout."""

    def __init__(
        self,
        *,
        variable_order: VariableOrder = "lowest_index",
        deadline: float | None = None,
    ) -> None:
        self._variable_order: VariableOrder = variable_order
        self._deadline = deadline
        self.sat_calls = 0
        self.decisions = 0
        self.propagations = 0
        self.backtracks = 0
        self.dpll_runtime_s = 0.0

    def __call__(
        self,
        clauses: tuple[tuple[int, ...], ...],
        n_vars: int,
        assumptions: tuple[int, ...] = (),
    ) -> SATResult:
        if self._deadline is not None and time.perf_counter() > self._deadline:
            raise _SolveTimeoutError("per-puzzle timeout exceeded")
        result = dpll_solve(
            clauses,
            n_vars,
            assumptions=assumptions,
            variable_order=self._variable_order,
        )
        self.sat_calls += 1
        self.decisions += result.stats.decisions
        self.propagations += result.stats.propagations
        self.backtracks += result.stats.backtracks
        self.dpll_runtime_s += result.stats.runtime_s
        if self._deadline is not None and time.perf_counter() > self._deadline:
            raise _SolveTimeoutError("per-puzzle timeout exceeded")
        return result


class _OracleAdapter:
    """EntailmentOracle backed by the same instrumented encoder and SAT solver."""

    def __init__(self, encode: EncodeFn, solver: _InstrumentedSolver) -> None:
        self._encode = encode
        self._solver = solver

    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        kb = self._encode(state)
        var = kb.var_map.primary[cell]
        assumption = (-var,) if status == "criminal" else (var,)
        return self._solver(kb.clauses, kb.var_map.total_vars, assumption).status == "UNSAT"


def _run_once(
    puzzle: Puzzle,
    *,
    encode: EncodeFn = default_encode_kb,
    variable_order: VariableOrder = "lowest_index",
    timeout_s: float | None = None,
) -> TrialMeasurement:
    """Execute one full solve of an already-loaded puzzle (loading excluded from timing)."""
    start_time = time.perf_counter()
    deadline = (start_time + timeout_s) if timeout_s is not None else None
    solver = _InstrumentedSolver(variable_order=variable_order, deadline=deadline)
    oracle = _OracleAdapter(encode, solver)
    engine = GameEngine(puzzle, oracle)
    agent = LogicAgent(encode, solver)

    deduction_steps = 0
    reveal_waves = 0
    last_kb_primary = puzzle.n * puzzle.n
    last_kb_aux = 0
    last_kb_clauses = 0

    def on_step(event: DeductionStep, _next_state: PublicState) -> None:
        nonlocal deduction_steps, reveal_waves, last_kb_primary, last_kb_aux, last_kb_clauses
        deduction_steps += 1
        if event.newly_revealed_clue is not None:
            reveal_waves += 1
        last_kb_primary = event.kb_counts.primary_vars
        last_kb_aux = event.kb_counts.aux_vars
        last_kb_clauses = event.kb_counts.clause_count

    try:
        outcome = agent.solve(engine, on_step=on_step)
        final_kb = encode(engine.public_state())
        last_kb_primary = final_kb.primary_vars
        last_kb_aux = final_kb.aux_vars
        last_kb_clauses = final_kb.clause_count
        elapsed_s = time.perf_counter() - start_time

        status: RunStatus
        error_msg: str | None = None
        if outcome in ("solved", "unknown", "inconsistent"):
            status = outcome
        else:
            status = "error"
            error_msg = f"unexpected agent outcome: {outcome}"

        counts = RunCounts(
            primary_vars=last_kb_primary,
            aux_vars=last_kb_aux,
            clauses=last_kb_clauses,
            sat_calls=solver.sat_calls,
            decisions=solver.decisions,
            propagations=solver.propagations,
            backtracks=solver.backtracks,
            deduction_steps=deduction_steps,
            reveal_waves=reveal_waves,
            runtime_s=elapsed_s,
        )
        return TrialMeasurement(
            result=RunResult(
                puzzle_id=puzzle.id,
                status=status,
                counts=counts if status != "error" else None,
                error_message=error_msg,
            ),
            dpll_internal_runtime_s=solver.dpll_runtime_s if status != "error" else None,
        )
    except _SolveTimeoutError as exc:
        elapsed_s = time.perf_counter() - start_time
        counts = RunCounts(
            primary_vars=last_kb_primary,
            aux_vars=last_kb_aux,
            clauses=last_kb_clauses,
            sat_calls=solver.sat_calls,
            decisions=solver.decisions,
            propagations=solver.propagations,
            backtracks=solver.backtracks,
            deduction_steps=deduction_steps,
            reveal_waves=reveal_waves,
            runtime_s=elapsed_s,
        )
        return TrialMeasurement(
            result=RunResult(
                puzzle_id=puzzle.id,
                status="timeout",
                counts=counts,
                error_message=str(exc),
            ),
            dpll_internal_runtime_s=solver.dpll_runtime_s,
        )
    except Exception as exc:
        return TrialMeasurement(
            result=RunResult(
                puzzle_id=puzzle.id,
                status="error",
                counts=None,
                error_message=f"{type(exc).__name__}: {exc}",
            ),
            dpll_internal_runtime_s=None,
        )


def _deterministic_signature(counts: RunCounts) -> tuple[int, ...]:
    return (
        counts.primary_vars,
        counts.aux_vars,
        counts.clauses,
        counts.sat_calls,
        counts.decisions,
        counts.propagations,
        counts.backtracks,
        counts.deduction_steps,
        counts.reveal_waves,
    )


def benchmark_puzzle(
    puzzle: Puzzle,
    *,
    runs: int = 3,
    encode: EncodeFn = default_encode_kb,
    variable_order: VariableOrder = "lowest_index",
    timeout_s: float | None = None,
) -> BenchRecord:
    """Measure one puzzle over ``runs`` trials (default 3) using Boundary 5's protocol.

    - ``timeout_s`` is enforced cooperatively before and after each DPLL call.
    - Order-independent aggregation:
      1. If any trial ends in ``status="error"``, returns an error ``RunResult`` with
         ``counts=None``.
      2. If any trial ends in ``status="timeout"``, returns ``status="timeout"`` with median
         runtime computed strictly over the timeout trials (never mixing solved and timeout
         populations, and never crashing with ``AssertionError``).
      3. Otherwise, asserts all deterministic counts and statuses are identical across runs
         and takes the median of per-puzzle ``runtime_s`` across all runs.
    """
    if runs < 1:
        raise ValueError(f"runs must be >= 1, got {runs}")

    trials = [
        _run_once(puzzle, encode=encode, variable_order=variable_order, timeout_s=timeout_s)
        for _ in range(runs)
    ]

    # 1. Any error trial takes precedence regardless of run order (Boundary 5).
    for trial in trials:
        if trial.result.status == "error" or trial.result.counts is None:
            return BenchRecord(
                result=trial.result, runs=runs, per_call_avg_ms=None, per_step_avg_ms=None
            )

    # 2. Any timeout trial reports timeout regardless of run order; aggregate timeout trials only.
    timeout_trials = [t for t in trials if t.result.status == "timeout"]
    if timeout_trials:
        timeout_trials_sorted = sorted(
            timeout_trials,
            key=lambda t: t.result.counts.runtime_s if t.result.counts is not None else 0.0,
        )
        rep = timeout_trials_sorted[len(timeout_trials_sorted) // 2]
        assert rep.result.counts is not None
        median_runtime_s = statistics.median(
            t.result.counts.runtime_s for t in timeout_trials if t.result.counts is not None
        )
        dpll_times = [
            t.dpll_internal_runtime_s
            for t in timeout_trials
            if t.dpll_internal_runtime_s is not None
        ]
        median_dpll_s = statistics.median(dpll_times) if dpll_times else 0.0
        c = rep.result.counts
        timeout_counts = RunCounts(
            primary_vars=c.primary_vars,
            aux_vars=c.aux_vars,
            clauses=c.clauses,
            sat_calls=c.sat_calls,
            decisions=c.decisions,
            propagations=c.propagations,
            backtracks=c.backtracks,
            deduction_steps=c.deduction_steps,
            reveal_waves=c.reveal_waves,
            runtime_s=median_runtime_s,
        )
        per_call_avg_ms = (median_dpll_s / c.sat_calls * 1000.0) if c.sat_calls > 0 else 0.0
        per_step_avg_ms = (
            (median_runtime_s / c.deduction_steps * 1000.0) if c.deduction_steps > 0 else 0.0
        )
        return BenchRecord(
            result=RunResult(
                puzzle_id=puzzle.id,
                status="timeout",
                counts=timeout_counts,
                error_message=rep.result.error_message,
            ),
            runs=runs,
            per_call_avg_ms=per_call_avg_ms,
            per_step_avg_ms=per_step_avg_ms,
        )

    # 3. Deterministic non-timeout outcomes: assert identical status and operation counts (B5).
    first = trials[0].result
    assert first.counts is not None
    expected_sig = _deterministic_signature(first.counts)
    for trial in trials[1:]:
        if trial.result.status != first.status or trial.result.counts is None:
            raise AssertionError(
                f"non-deterministic status on {puzzle.id}: "
                f"{first.status} vs {trial.result.status}"
            )
        actual_sig = _deterministic_signature(trial.result.counts)
        if actual_sig != expected_sig:
            raise AssertionError(
                f"non-deterministic counts on {puzzle.id}: {expected_sig} vs {actual_sig}"
            )

    median_runtime_s = statistics.median(
        t.result.counts.runtime_s for t in trials if t.result.counts is not None
    )
    dpll_times = [
        t.dpll_internal_runtime_s for t in trials if t.dpll_internal_runtime_s is not None
    ]
    median_dpll_s = statistics.median(dpll_times) if dpll_times else 0.0

    c = first.counts
    median_counts = RunCounts(
        primary_vars=c.primary_vars,
        aux_vars=c.aux_vars,
        clauses=c.clauses,
        sat_calls=c.sat_calls,
        decisions=c.decisions,
        propagations=c.propagations,
        backtracks=c.backtracks,
        deduction_steps=c.deduction_steps,
        reveal_waves=c.reveal_waves,
        runtime_s=median_runtime_s,
    )
    per_call_avg_ms = (median_dpll_s / c.sat_calls * 1000.0) if c.sat_calls > 0 else 0.0
    per_step_avg_ms = (
        (median_runtime_s / c.deduction_steps * 1000.0) if c.deduction_steps > 0 else 0.0
    )

    return BenchRecord(
        result=RunResult(
            puzzle_id=puzzle.id,
            status=first.status,
            counts=median_counts,
            error_message=first.error_message,
        ),
        runs=runs,
        per_call_avg_ms=per_call_avg_ms,
        per_step_avg_ms=per_step_avg_ms,
    )


def run_benchmark_suite(
    puzzle_paths: Sequence[Path],
    *,
    runs: int = 3,
    encode: EncodeFn = default_encode_kb,
    variable_order: VariableOrder = "lowest_index",
    timeout_s: float | None = None,
) -> list[BenchRecord]:
    """Load and benchmark a fixed sequence of puzzle files; failures are never dropped."""
    records: list[BenchRecord] = []
    for path in puzzle_paths:
        try:
            puzzle = load_puzzle(path)
        except Exception as exc:
            records.append(
                BenchRecord(
                    result=RunResult(
                        puzzle_id=path.stem,
                        status="error",
                        counts=None,
                        error_message=f"{type(exc).__name__}: {exc}",
                    ),
                    runs=runs,
                    per_call_avg_ms=None,
                    per_step_avg_ms=None,
                )
            )
            continue
        records.append(
            benchmark_puzzle(
                puzzle,
                runs=runs,
                encode=encode,
                variable_order=variable_order,
                timeout_s=timeout_s,
            )
        )
    return records


def _row_cells(record: BenchRecord) -> list[str]:
    """Render one BenchRecord into display cells; error runs render '-' for every metric (B5)."""
    res = record.result
    if res.counts is None:
        return [res.puzzle_id, res.status] + [ERROR_DASH] * 11

    c = res.counts
    per_call = (
        f"{record.per_call_avg_ms:.3f}" if record.per_call_avg_ms is not None else ERROR_DASH
    )
    per_step = (
        f"{record.per_step_avg_ms:.3f}" if record.per_step_avg_ms is not None else ERROR_DASH
    )
    return [
        res.puzzle_id,
        res.status,
        str(c.primary_vars),
        str(c.aux_vars),
        str(c.clauses),
        str(c.sat_calls),
        str(c.decisions),
        str(c.propagations),
        str(c.backtracks),
        str(c.deduction_steps),
        f"{c.runtime_s * 1000.0:.2f}",
        per_step,
        per_call,
    ]


TABLE_HEADERS = [
    "Puzzle",
    "Status",
    "Primary Vars",
    "Aux Vars",
    "Clauses",
    "SAT Calls (all DPLL)",
    "Decisions",
    "Propagations",
    "Backtracks",
    "Steps",
    "Puzzle Time (ms, per-puzzle median)",
    "Step Time (ms, per-step)",
    "Call Time (ms, per-call)",
]


def format_markdown_table(records: Sequence[BenchRecord]) -> str:
    """Format benchmark records as a Markdown table with explicit runtime scopes."""
    header_line = "| " + " | ".join(TABLE_HEADERS) + " |"
    sep_line = "| " + " | ".join(["---"] * len(TABLE_HEADERS)) + " |"
    rows = ["| " + " | ".join(_row_cells(rec)) + " |" for rec in records]
    return "\n".join([header_line, sep_line, *rows]) + "\n"


def format_csv(records: Sequence[BenchRecord]) -> str:
    """Format benchmark records as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(TABLE_HEADERS)
    for rec in records:
        writer.writerow(_row_cells(rec))
    return buf.getvalue()


_LATEX_ESCAPE_TABLE = str.maketrans(
    {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
)


def _escape_latex(text: str) -> str:
    return text.translate(_LATEX_ESCAPE_TABLE)


def format_latex_table(records: Sequence[BenchRecord]) -> str:
    """Format benchmark records as a booktabs LaTeX tabular fragment for Report/tables/."""
    lines = [
        "% Auto-generated by griductive.bench.harness (Boundary 5: median of 3 runs).",
        "% SAT Calls counts every DPLL invocation (including entailment checks).",
        "% Timeout rows report median runtime over timeout trials only (cooperative timeout).",
        r"\begin{tabular}{@{}llrrrrrrrrrrr@{}}",
        r"\toprule",
        (
            r"Puzzle & Status & $V_p$ & $V_a$ & Clauses & SAT Calls & "
            r"Dec. & Prop. & BT & Steps & "
            r"\shortstack{Puzzle\\(ms)} & \shortstack{Step\\(ms)} & \shortstack{Call\\(ms)} \\"
        ),
        r"\midrule",
    ]
    for rec in records:
        escaped = [_escape_latex(cell) for cell in _row_cells(rec)]
        lines.append(" & ".join(escaped) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}", ""])
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Griductive Solver benchmark harness (§4.5)")
    parser.add_argument(
        "--puzzles-dir",
        type=Path,
        default=Path("Source/griductive/core/puzzles"),
        help="Directory containing benchmark JSON puzzles.",
    )
    parser.add_argument("--runs", type=int, default=3, help="Number of runs per puzzle (B5: 3).")
    parser.add_argument(
        "--variable-order",
        choices=("lowest_index", "static_frequency"),
        default="lowest_index",
        help="DPLL variable-selection order (ADR-006).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Cooperative per-puzzle timeout in seconds (checked around each DPLL call).",
    )
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=None,
        help="Optional directory to write bench_results.{md,csv,tex}.",
    )
    args = parser.parse_args(argv)

    paths = sorted(args.puzzles_dir.glob("*.json"))
    records = run_benchmark_suite(
        paths,
        runs=args.runs,
        variable_order=args.variable_order,
        timeout_s=args.timeout,
    )

    md = format_markdown_table(records)
    print(md)

    if args.export_dir is not None:
        args.export_dir.mkdir(parents=True, exist_ok=True)
        (args.export_dir / "bench_results.md").write_text(md, encoding="utf-8")
        (args.export_dir / "bench_results.csv").write_text(format_csv(records), encoding="utf-8")
        (args.export_dir / "bench_results.tex").write_text(
            format_latex_table(records), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
