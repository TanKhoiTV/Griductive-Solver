"""Reproduce the 3x3 worked trace for report issue #34.

Run from the repository root with Source/ on PYTHONPATH. This report adapter
composes the existing core encoders; it is not the benchmark harness or GUI wiring.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from griductive.core.contracts import Cell, EncodedKB, PublicState, Status
from griductive.core.engine import GameEngine
from griductive.core.loader import load_puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.counting import encode_counting_clue
from griductive.logic.dpll import solve
from griductive.logic.uniqueness import uniqueness_check
from griductive.logic.varmap import build_var_map

ROOT = Path(__file__).resolve().parents[1]
PUZZLE = Path("Source/griductive/core/puzzles/bench_3x3_01.json")


def encode_public(state: PublicState) -> EncodedKB:
    """Encode revealed clues and proved verdicts, matching the benchmark-set tests."""
    variables = build_var_map(state.cells)
    clauses: list[tuple[int, ...]] = []
    for card in state.revealed:
        encoder = (
            encode_binary_clue if card.clue.kind in {"fact", "same", "different"}
            else encode_counting_clue
        )
        clauses.extend(tuple(clause) for clause in encoder(card.clue, variables))
    clauses.extend(
        (variables.primary[cell] if status == "criminal" else -variables.primary[cell],)
        for cell, status in state.proved
    )
    return EncodedKB(variables, tuple(clauses), len(variables.primary), 0, len(clauses))


class PublicOracle:
    def entails(self, state: PublicState, cell: Cell, status: Status) -> bool:
        kb = encode_public(state)
        variable = kb.var_map.primary[cell]
        opposite = -variable if status == "criminal" else variable
        return solve(kb.clauses, kb.var_map.total_vars, (opposite,)).status == "UNSAT"


def source_hash(path: Path) -> str:
    # Normalize platform line endings so Windows and Linux reproduce the same data.
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def main() -> None:
    puzzle = load_puzzle(ROOT / PUZZLE)
    engine = GameEngine(puzzle, PublicOracle())
    initial = engine.public_state()
    initial_kb = encode_public(initial)
    agent = LogicAgent(encode_public, solve)
    outcome = agent.solve(engine)
    if outcome != "solved":
        raise RuntimeError(f"Report example did not solve: {outcome}")

    # The completed run has disclosed every clue. Keep only the initial facts:
    # feeding all earned verdicts to this separate check would make it circular.
    final = engine.public_state()
    full_kb = encode_public(PublicState(
        final.n, final.cells, final.revealed, initial.proved, (),
    ))
    uniqueness_calls = []

    def record_solve(clauses, n_vars):
        result = solve(clauses, n_vars)
        uniqueness_calls.append((clauses, result))
        return result

    uniqueness = uniqueness_check(full_kb, solve=record_solve)
    if uniqueness != "UNIQUE":
        raise RuntimeError(f"Report example is not unique: {uniqueness}")
    steps = agent.trace_as_dicts()
    for step in agent.trace:
        if step.verdict is None or step.newly_revealed_clue is None:
            raise RuntimeError(f"Accepted step {step.step} has incomplete reveal data")
        cell, status = step.verdict
        opposite = "innocent" if status == "criminal" else "criminal"
        if not any(q.cell == cell and q.assumed == opposite and q.result == "UNSAT"
                   for q in step.sat_queries):
            raise RuntimeError(f"Missing proof for step {step.step}")

    sources = [PUZZLE, Path(__file__).resolve().relative_to(ROOT)]
    sources.extend(Path("Source/griductive") / name for name in (
        "core/contracts.py", "core/engine.py", "core/loader.py", "core/puzzle.py",
        "logic/agent.py", "logic/binary.py", "logic/counting.py", "logic/dpll.py",
        "logic/trace.py", "logic/uniqueness.py", "logic/varmap.py",
    ))
    data = {
        "puzzle_id": puzzle.id,
        "source_sha256": {path.as_posix(): source_hash(ROOT / path) for path in sources},
        "initial_proved": initial.proved,
        "initial_clue_ids": [card.clue.id for card in initial.revealed],
        "initial_clause_count": initial_kb.clause_count,
        "primary_map": dict(initial_kb.var_map.primary),
        "solve_outcome": outcome,
        "steps": steps,
        "final_proved": final.proved,
        "final_clause_count": encode_public(final).clause_count,
        "uniqueness": {
            "result": uniqueness,
            "primary_vars": full_kb.primary_vars,
            "aux_vars": full_kb.aux_vars,
            "clause_count": full_kb.clause_count,
            "sat_results": [result.status for _, result in uniqueness_calls],
            "blocking_clause": uniqueness_calls[1][0][-1],
        },
    }
    destination = ROOT / "Report/data/agent-3x3-trace.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    lines = [
        "% Generated by tools/export_agent_report_trace.py; do not edit rows by hand.",
        r"\begin{tabularx}{\textwidth}{@{}rXllrrrr@{}}",
        r"\toprule",
        r"$t$ & Clue đang mở & Phán quyết & Clue mới & $P$ & $A$ & $C$ & $Q$ \\",
        r"\midrule",
    ]
    for event in agent.trace:
        if event.verdict is None or event.newly_revealed_clue is None:
            raise RuntimeError(f"Accepted step {event.step} has incomplete reveal data")
        cell, status = event.verdict
        verdict = "C" if status == "criminal" else "I"
        active = ", ".join(event.active_clue_ids)
        counts = event.kb_counts
        lines.append(
            f"{event.step} & {active} & {cell}: {verdict} & "
            f"{event.newly_revealed_clue.id} & {counts.primary_vars} & {counts.aux_vars} & "
            f"{counts.clause_count} & {len(event.sat_queries)} " + r"\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabularx}"])
    table = ROOT / "Report/tables/agent-3x3-trace.tex"
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Exported {len(steps)} accepted steps; {uniqueness}; {destination.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
