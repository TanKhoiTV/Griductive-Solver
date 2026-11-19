# ADR-005: Cardinality encoding

## Status

Accepted

## Date

2026-11-09

## Context

§3.3 allows any correct cardinality encoding and notes that required regions are small enough for a direct combinatorial one. §4.6 requires a derivation for at least one counting clue. The encoder must support EXACTLY, AT_LEAST and AT_MOST over rows, columns, neighbors and explicit cell lists.

## Decision

Use **direct combinatorial encoding**: enumerate and forbid invalid subsets of the region.

- `AT_MOST(k, R)`: for every subset `S` of `R` with `|S| = k + 1`, emit one clause `(OR over i in S of not C_i)`.
- `AT_LEAST(k, R)`: for evert subset `S` of `R` with `|S| = |R| - k + 1`, emit one clause `(OR over i in S of C_i)`. Equivalently, `AT_MOST(|R| - k, R)` over the negated literals.
- `EXACTLY(k, R)`: both of the above (`AT_LEAST(k, R) ∧ AT_MOST(k, R)`).

This encoding introduces **no auxiliary variables**; all clauses are over primary variables only.

## Alternatives Considered

### Sequential counter

- Pros: linear number of clauses; scales better for large regions.
- Cons: introduces many auxiliary variables; harder to derive and verify in the report.
- Rejected: regions are small (up to 8 neighbors), so the combinatorial blow-up is acceptable and the derivation is simpler.

## Consequences

- No auxiliary variables are introduced by the cardinality encoding itself; only primary variables are used. (ADR-004's regional count comparison may add selectors on top of this.)
- Clause counts: `C(|R|, k + 1)` clauses for `AT_MOST`, and `C(|R|, |R| - k + 1)` clauses for `AT_LEAST`. They grow combinatorially with region size and `k`, but remain manageable for grids up to 5x5.
- The report derivation for one counting clue can be written directly from the forbidden-subset list.
- Issue #39 (counting templates) and #41 (compound clue extension) depend on this choice.
