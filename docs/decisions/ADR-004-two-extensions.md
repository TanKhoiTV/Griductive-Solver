# ADR-004: Extensions

## Status

Accepted

## Date

2026-11-09

## Context

§3.2 requires each team to implement at least two distinct extensions beyond the six core templates (FACT, SAME, DIFFERENT, EXACTLY, AT_LEAST, AT_MOST). Candidate families include parity, comparison of regional counts, connectivity, compound clues, and advanced region expressions (intersections, common neighbors, boundary cells, corners, cells between two named characters).

Role C (CNF Encoder) needs to settle the two extensions early so that:

- The implementation scope for issues #40 and #41 is clear.
- Automatic encoding and direct semantic evaluators can be designed consistently.
- The report has clear derivations and witness puzzles.

## Decision

We the two following extensions:

1. Regional count comparison
    - Example: "The number of Criminals in row 1 equals the number of Criminals in column A."
    - Meaning: count(row 1) = count(column A).
2. Compound clue
    - Example: "If A is a Criminal, then row 1 has at least 2 Criminals; if A is Innocent, then row 1 has exactly 0 Criminals."
    - Meaning: combine multiple logical conditions into a single clue.

## Alternatives Considered

### Proposal (b): parity + advanced region

- Pros: richer report narrative and stronger demonstration of encoder capability.
- Cons: parity requires a chain of auxiliary variables; advanced regions introduce many edge cases (boundary, corners, empty regions).
- Rejected: increases implementation and derivation effort without clear benefit for the current scope.

### Choosing two extensions for other families (connectivity, other advanced regions)

- Pros: flexible.
- Cons: no clear witness puzzle of derivation play yet; risk of scope creep.
- Rejected: prefer two extensions that are short, easy to derive and easy to verify.

## Consequences

- The encoder implements and verifies exactly two extensions: regional count comparison and compound clue.
- Auxiliary variables stay minimal, keeping variables and clause counts clear.
- The report can provide concise derivations for both extensions.
- Witness puzzles will be added for each extension in issues #40 and #41.
- The compound clue contains cardinality constraints (`at least 2`, `exactly 0`), so the second extension cannot land before ADR-005 decides the counting encoding. This ordering is already reflected in the issue graph (`#41` is blocked by `#39`).
