# Public-only Hint (issue #22)

`LogicAgent.hint(state)` returns an immutable `HintResult` from
`griductive.logic.agent`. Its `outcome`, `cell` and `status` attributes match the
existing GUI hint consumer. The method takes only `PublicState`, reuses
`next_forced`, and does not submit a verdict, reveal a card, or retain a snapshot.
The injected encoder and SAT solver have the same public-only responsibilities
as the deduction path.

| Outcome | Meaning | Cell / status |
|---|---|---|
| `FORCED` | First provable unresolved character in row-major order | Proved cell and status |
| `SOLVED` | No unresolved characters; the KB is consistent | Both `None` |
| `UNKNOWN` | Unresolved characters remain but no verdict follows | Both `None` |
| `INCONSISTENT` | Current public KB has no model | Both `None` |

As decided in ADR-007, a verdict need not have a single supporting clue, so the
hint identifies the character rather than inventing a clue ID. The GUI may
highlight `result.cell` without parsing clues or invoking SAT itself.

Issue #22's nonempty-hint requirement is enforced by always returning an explicit
result. A valid no-guess puzzle must return `FORCED` until solved. `UNKNOWN` is a
diagnostic for a stalled/invalid puzzle or incomplete public KB, not permission to
guess or consult the solution. Uniqueness of the complete clue set alone does not
prove that the currently revealed subset has a forced verdict.

`tests/test_hint.py` exercises the production encoders and DPLL, including
combined counting knowledge, both statuses, deterministic selection, unchanged
snapshots, all terminal outcomes, and a snapshot that rejects non-public field
access. The architecture contract suite additionally scans the logic layer for
forbidden puzzle/hidden-field access.

This issue implements the Agent method. Wiring the real Agent into the GUI entry
point and scheduling Hint on a worker remain integration concerns.
