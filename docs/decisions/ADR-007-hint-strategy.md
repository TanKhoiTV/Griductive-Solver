# ADR-007: Hint strategy

## Status

Proposed

## Date

2026-11-10

## Context

Sections 4.1 and 4.4 allow Hint to point to a character whose verdict can be proved
from the current public knowledge. Section 3.4 distinguishes an inconclusive query
from an inconsistent knowledge base. Boundaries 1 and 3 in
[the project spec](../role-split-and-boundaries.md) give the Agent access to
`PublicState` only and give issue #13 responsibility for choosing the hint result.

## Decision

`LogicAgent.hint(state: PublicState)` reuses the Agent's entailment and next-forced
logic. It builds the current knowledge base from revealed clues and proved verdicts
and selects the first forced unresolved cell in row-major order.

The result distinguishes four outcomes:

- `FORCED` includes the cell and its proved status.
- `SOLVED` means no cells remain unresolved and the knowledge base is consistent.
- `UNKNOWN` means unresolved cells remain and neither status is forced for any of them.
- `INCONSISTENT` means the current knowledge base has no model.

The GUI can highlight the forced cell. The result omits a clue ID because a
verdict may follow from several clues together.

Under Boundary 1, the Engine gives Hint a `PublicState` snapshot. Unrevealed
cells expose only their ID, name and profession. Status and clue content are
available only through revealed cards and proved verdicts. Hint has no Engine
or puzzle reference and leaves the board unchanged.

## Alternatives Considered

### Return a revealed clue with the forced cell

- **Pros:** Can explain where to look when a single clue is sufficient.
- **Cons:** The narrowest clue that mentions a cell may prove nothing on its own.
  Finding and checking a supporting set adds SAT calls and a separate policy.
- **Rejected:** Section 4.4 allows a forced cell alone, and reusing the deduction
  path keeps both choices consistent.

## Consequences

- A no-guess puzzle intended to advance must offer a forced move while unresolved
  cells remain. If the public state stalls, the GUI shows that no hint can be proved.
  A unique solution from the complete clue set does not guarantee progress from the
  currently revealed subset.
- Hint can be tested using public snapshots with forced, solved, stalled and
  inconsistent states. The implementation belongs to issue #22.
