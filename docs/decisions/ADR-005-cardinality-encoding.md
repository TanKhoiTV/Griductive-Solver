# ADR-005: Cardinality encoding

## Status

Accepted

## Date

2026-11-09

## Context

§3.3 allows any correct cardinality encoding and notes that required regions are small enough for a direct combinatorial one. §4.6 requires a derivation for at least one counting clue. The encoder must support EXACTLY, AT_LEAST and AT_MOST over rows, columns, neighbors and explicit cell lists.

## Decision

Use **direct combinatorial encoding**: enumerate and forbid invalid subsets of the region.

- `AT_MOST(k, R)`: forbid every subset of `R` of size `k + 1`.
- `AT_LEAST(k, R)`: forbid every subset of `R` of size `|R| - k + 1` whose complaint has fewer than `k` (equivalently, forbid subsets of size `|R| - k + 1`?); in practice, enumerate subsets of size `|R| - k + 1` and require at least one true. A simpler equivalent: `AT_LEAST(k, R)` is `¬AT_MOST(k - 1, R)`.
- `EXACTLY(k, R)`: `AT_LEAST(k, R) ∧ AT_MOST(k, R)`.

This encoding introduces **no auxiliary variables**; all clauses are over primary variables only.

## Alternatives Considered

### Sequential counter

- Pros: linear number of clauses; scales better for large regions.
- Cons: introduces many auxiliary variables; harder to derive and verify in the report.
- Rejected: regions are small (up to 8 neighbors), so the combinatorial blow-up is acceptable and the derivation is simpler.

## Consequences

- No auxiliary variables are introduced by cardinality encoding; only primary variables are used.
- Clause counts grow combinatorially with region size and `k`, but remain manageable for grids up to 5x5.
- The report derivation for one counting clue can be written directly from the forbidden-subset list.
- Issue #39 (counting templates) and #41 (compound clue extension) depend on this choice.
