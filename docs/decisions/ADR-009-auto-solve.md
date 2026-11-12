# ADR-009: Auto Solve semantics

## Status

Proposed

## Date

2026-11-10

## Context

Boundaries 1, 3 and 4 in [the project spec](../role-split-and-boundaries.md) divide
responsibility for verdicts, reveals and rendering. Sections 2.2, 4.1 and 4.4 require
the Engine to reveal a clue only after it accepts a proved verdict. Manual play and
Auto Solve need the same transition. Issue #15 must settle the return value before
the shared contract in issue #1 is frozen.

## Decision

- The Engine owns the only reveal path. Its `submit_verdict` records the status
  and performs the reveal as one transition after the verdict is accepted. Any
  `reveal_clue` helper is private to the Engine and called only from this path.
  This replaces the separate caller-facing `reveal_clue` operation proposed in
  Boundaries 1 and 4. The Engine returns the clue in
  `VerdictResult.revealed: Clue | None`. On both rejection outcomes,
  `VerdictResult.revealed` is `None` and the public state stays unchanged.
- Manual play submits a verdict to the Engine and renders the resulting
  `PublicState`. Auto Solve uses the same Engine call for each forced verdict.
  After an accepted result, the Agent records its revealed clue in the deduction
  trace and reads a fresh `PublicState` for the next step.
- Auto Solve runs on one background worker. After each accepted verdict, the
  per-step callback receives the `DeductionStep` and the resulting `PublicState`.
  The GUI dispatches updates to its UI thread and prevents overlapping verdict,
  load, restart or solve operations while the worker owns the Engine.
- The loop stops when all cells are solved, the current knowledge base is
  inconsistent, or no unresolved cell has a forced verdict. If the Engine rejects
  a submitted verdict, the loop stops and reports that outcome without emitting a
  reveal event.

## Alternatives Considered

### Agent or GUI calls a separate reveal operation

- **Pros:** Separates verdict acceptance from reveal for animation or step-by-step play.
- **Cons:** Callers must coordinate two operations. A missed or duplicate reveal can
  leave the displayed board and the Agent's knowledge at different steps.
- **Rejected:** The Engine can commit both changes together. The GUI can animate the
  accepted result from the callback.

### Run the full deduction loop on the UI thread

- **Pros:** Simpler state ownership and direct updates to widgets.
- **Cons:** Repeated SAT queries can block redraws and input.
- **Rejected:** Boundary 4 calls for an asynchronous solve with per-step updates.

## Consequences

- Issue #1 owns the contract update. PR #55 adds `revealed` to `VerdictResult`
  before freezing the shared contract.
- The Engine can test a single state transition for accepted and rejected verdicts.
  The Agent and GUI both consume public results from that transition.
- The GUI owns scheduling and presentation. The deduction loop remains usable by
  the benchmark without a GUI.
