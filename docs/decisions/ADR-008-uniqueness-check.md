# ADR-008: Uniqueness check method

## Status

Proposed

## Date

2026-11-10

## Context

Sections 2.2 and 4.4 require a separate check that the complete clue set determines
exactly one assignment of character statuses. Boundary 3 in
[the project spec](../role-split-and-boundaries.md) keeps this check separate from
step-by-step deduction. An encoding can introduce auxiliary variables whose values
do not identify a different puzzle solution.

## Decision

Puzzle validation compiles the complete clue set into CNF for this check. The
incremental `KB_t` contains only revealed clues and proved verdicts during play.
The uniqueness check runs separately from Hint and Auto Solve and uses no hidden
solution labels or verdicts acquired during play.

1. Solve the full CNF. If the result is `UNSAT`, return `INCONSISTENT`.
2. For each primary variable `i` in the SAT model, put `-i` into a single blocking
   clause if the model sets `i` to true, or `i` if it sets `i` to false. Use the
   primary variable indices from the variable map and read values at `assignment[i - 1]`.
3. Solve the same CNF with that clause appended. Return `UNIQUE` on `UNSAT`, or
   `AMBIGUOUS` on `SAT`.

The blocking clause rules out every auxiliary completion of the first character
assignment and preserves every assignment that changes at least one character's
status. A second `SAT` result therefore witnesses a different puzzle solution.
The result is a value in all three cases. The check costs one SAT call for
inconsistent input and two otherwise.

## Alternatives Considered

### Block the full SAT assignment

- **Pros:** Uses the same two-call structure and needs no primary variable map.
- **Cons:** A second assignment may differ only on an auxiliary variable.
- **Rejected:** That would report two solutions for the same set of character statuses.

### Re-solve under one opposite primary literal at a time

- **Pros:** Correctly detects a second character assignment and needs no extra CNF clause.
- **Cons:** With `P` primary variables, it can take `P + 1` SAT calls including the
  initial solve.
- **Rejected:** A single blocking clause tests all possible primary differences at once.

## Consequences

- The original CNF stays available for reuse because the extra clause is local to
  the second call.
- Issue #45 should cover inconsistent input, a genuinely ambiguous puzzle and a
  unique primary assignment with multiple auxiliary completions.
- This check establishes uniqueness with every clue available. The deduction trace
  separately establishes whether the player can reach the solution without guessing.
