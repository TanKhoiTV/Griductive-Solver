# ADR-006: DPLL Variable Selection

## Status

Accepted

## Date

2026-11-09

## Context

Section 4.3 (§4.3) and Boundary 2 of `docs/role-split-and-boundaries.md` require the DPLL SAT solver
to employ a deterministic variable selection order:
- "3. Deterministic variable selection."
- "4. Recursive branching and backtracking."
- "6. Recording decisions, propagations, backtracks, and runtime."

When unit propagation terminates without conflict and unassigned variables remain, DPLL must select an
unassigned variable to branch upon. If this choice relies on non-deterministic iteration (e.g. iterating over
an unordered Python `set` or `dict`, where hash seeds vary across processes), two runs on the exact same CNF
formula could explore different branches and yield divergent operation counts.

Section 4.5 (§4.5) requires benchmarking across multiple puzzle instances with reproducible metrics
(`decisions`, `propagations`, `backtracks`). Consistent search behavior across runs is required for fair
comparison. Therefore, a total and reproducible variable-selection order must be established.

## Decision

We select the **Lowest-Index Unassigned Variable** as the primary deterministic variable selection strategy:

1. **Deterministic Variable Order**:
   Variables are 1-based signed integers $1, \dots, V$. Primary variables $C_i$ correspond to characters
   and are mapped first per ADR-003. Auxiliary variables $A_j$ introduced by cardinality encodings are indexed
   strictly after primary variables. At each branch point, DPLL selects the unassigned variable with the
   smallest integer index:
   $$v^* = \min \{ v \in \{1, \dots, V\} \mid v \text{ is unassigned} \}$$
   This ordering is total, strictly reproducible, and requires zero dynamic overhead during search.

2. **Deterministic Value Branching Order**:
   When branching on variable $v^*$, the solver deterministically assigns $v^* = \text{True}$ (positive
   literal $+v^*$) on the first branch. If that branch conflicts, it backtracks and assigns $v^* = \text{False}$
   (negative literal $-v^*$) on the second branch.

3. **Static Frequency Order (Benchmarking Variant)**:
   For empirical evaluation in §4.5, a static clause-frequency ordering (counting variable occurrences across
   all initial clauses) may be computed once before search. Ties in frequency are broken strictly by lowest
   variable index, preserving total determinism.

## Alternatives Considered

### Dynamic Variable Selection (DLIS, VSIDS, dynamic Jeroslow-Wang)

- **Pros:** Can prune search trees on large industrial SAT instances.
- **Cons:** High runtime overhead on small grids ($3 \times 3$ to $5 \times 5$), and dynamic tie-breaking introduces subtle non-determinism.
- **Rejected:** Overly complex for small grid sizes and jeopardizes cross-platform count determinism.

### Unordered / Set-iteration Variable Selection

- **Pros:** Trivial to write without maintaining sorted order.
- **Cons:** Python hash randomization causes non-deterministic variable orders across runs and processes.
- **Rejected:** Violates §4.3 determinism and breaks §4.5 benchmark reproducibility.

### Static Frequency Order as Default

- **Pros:** Can reduce decision counts by branching on heavily constrained variables first.
- **Cons:** Less intuitive to follow in manual traces (§4.4) and report derivations (§4.6) than sequential variable index.
- **Rejected:** Kept as a configurable secondary heuristic for experiments (§4.5), while lowest-index remains the default.

## Consequences

- Search tree exploration is 100% deterministic and reproducible across multiple runs on identical CNF input.
- Deduction traces (§4.4) and report derivations (§4.6) are verifiable step-by-step.
- Satisfies Acceptance Criteria for Issue #12, Milestone M1, Boundary B2, and Rubric §4.3.
