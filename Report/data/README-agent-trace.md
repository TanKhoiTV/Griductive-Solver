# Agent worked example (issue #34)

The Vietnamese report fragment is `Report/sections/04-agent-uniqueness.tex`.
It describes the merged Agent, uniqueness checker and trace schema. The example
uses Role D's existing `bench_3x3_01` puzzle; provenance remains in `CREDITS.md`.

From the repository root, reproduce the data and table with Python 3.11 or 3.12:

```powershell
$env:PYTHONPATH = (Resolve-Path Source).Path
python tools/export_agent_report_trace.py
```

On a POSIX shell:

```sh
PYTHONPATH=Source python tools/export_agent_report_trace.py
```

No new dependency is needed by the exporter. It uses the real loader, GameEngine,
core-template encoders, DPLL and LogicAgent. Its public-state encoder adapter
follows `tests/test_bench_puzzles.py`; it does not replace the unified encoder,
benchmark harness or GUI integration.

Outputs:

- `Report/data/agent-3x3-trace.json`: all seven accepted steps, every assumption
  query, revealed clues, counts, initial facts, final verdicts, uniqueness result,
  blocking clause and normalized SHA-256 hashes of the input/implementation files.
- `Report/tables/agent-3x3-trace.tex`: the table consumed by the section.

No runtimes or timestamps are exported, so unchanged sources reproduce the same
artifacts. Hashes normalize line endings to avoid Windows/Linux differences.
Generated artifacts belong in the report data folder, never in puzzle JSON.

The report distinguishes:

- incremental public KB: revealed clues plus proved verdicts;
- full uniqueness KB: all clues plus only the initial face-up facts;
- per-step counts: before the accepted verdict/reveal;
- assumption-query records: exclude consistency and Engine checks, and are not a
  benchmark SAT-call counter.

For the final assembly in issue #27, input this standalone section after the DPLL
and entailment fragment. It supplies its own section heading, as the other owned
fragments do. Compile from the repository root so its table path resolves:

```tex
\input{Report/sections/04-agent-uniqueness.tex}
```

Required packages: `fontspec` with a Vietnamese-capable font, `amsmath`, `amssymb`,
`booktabs`, `tabularx` and `enumitem` (already present in the report skeleton).
This PR does not assemble other owners' sections or replace the final report PDF.
