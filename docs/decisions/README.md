# Decision records

One file per decision that constrains more than one module. The issue is the source of truth for
whether a decision is still open; this directory is where the decision itself lives once it is
made.

## Why these exist

Each of the nine decisions in `docs/role-split-and-boundaries.md` § Delegated decisions blocks
someone else's code. Settling them in a meeting means the reasoning evaporates; settling them in a
file means the next person can read why, and the report can cite it. One ADR per PR, so each is
reviewed on its own merits.

## The shape

Filename: `ADR-NNN-kebab-case-title.md`, numbered to match the decision number in the spec.

Six headings, in this order. The two that matter most are the last two, because a decision without
the alternatives it rejected is indistinguishable from an announcement.

```markdown
# ADR-NNN: Title

## Status

Proposed | Accepted | Superseded by ADR-NNN | Deprecated

## Date

YYYY-MM-DD

## Context

What forced a decision: the spec clause, the constraint, the thing that breaks either way.

## Decision

What we do, stated so a reader can implement it without asking a question.

## Alternatives Considered

### Name of the rejected option

- **Pros:** what it genuinely buys.
- **Cons:** what it costs, concretely.
- **Rejected:** the reason in one sentence.

## Consequences

What this commits us to, and what it makes impossible later.
```

The Alternatives section is the one that makes the ADR worth reading. A decision without the
options it rejected is indistinguishable from an announcement, and the next person will re-open it.

## Cite the ADR from the code it binds

A module that a decision constrains names the ADR, so the reason travels with the code:

```python
# Variables are 1-based and ordered by display name; see ADR-003 and primary_order().
```

That is also what stops an agent, or a future reader, from re-deciding something that was already
settled once.

## The nine

| ADR | Decision | Owner | Issue |
|---|---|---|---|
| ADR-001 | Report language | C | 7 |
| ADR-002 | GUI stack | B | 8 |
| ADR-003 | Puzzle data format and loader | A | 9 |
| ADR-004 | Which two extensions | C | 10 |
| ADR-005 | Cardinality encoding | C | 11 |
| ADR-006 | DPLL variable selection | D | 12 |
| ADR-007 | Hint strategy | E | 13 |
| ADR-008 | Uniqueness check method | E | 14 |
| ADR-009 | Auto Solve semantics | E, with B reviewing the async surface | 15 |

## Additional decisions

Decisions that are not delegated in the spec but constrain more than one module.

| ADR | Decision | Owner | Issue |
|---|---|---|---|
| ADR-010 | Extension region resolution | A, with C | 40 |

## Rules

1. **One ADR per PR**, and the PR closes exactly one issue.
2. **If the ADR changes a frozen shape**, the change goes through the issue that owns that clause,
   not into the ADR alone. ADR-009 is the live example: choosing the variant where `VerdictResult`
   carries the revealed clue changes issue #1, so it has to be decided before #1 merges.
3. **Superseding, not editing.** A decision that turns out wrong gets a new ADR that supersedes the
   old one. The old file keeps its text and its Status line changes. The lifecycle is
   Proposed → Accepted → Superseded or Deprecated, and old records are never deleted.
4. **Cite the clause.** Every Context section names the spec section or boundary it answers.
