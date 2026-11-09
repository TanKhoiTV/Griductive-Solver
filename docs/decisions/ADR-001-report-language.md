# ADR-001: Report language

## Status

Accepted

## Date

2026-11-09

## Context

§4.6 of the project specification leaves the report language open. The course is taught in Vietnamese, but the rubric and its technical terms are in English. The grader must be able to map report statements back to the rubric criteria, so the language choice affects readability for both the course audience and the grader.

## Decision

The report is written in Vietnamese, with English terms in parentheses on first use (e.g, "đơn vị truyền bá (unit propagation)").

## Alternatives Considered

### English only

- Pros: Direct alignment with the rubric wording.
- Cons: Less natural for the course audience and the Vietnamese-speaking team.
- Rejected: Vietnamese is the course language; English-only would reduce clarity for readers.

### Bilingual (full Vietnamese and English sections)

- Pros: Serves both audiences completely.
- Cons: Doubles the writing and review effort and risks the two versions drifting.
- Rejected: Parenthetical English terms on first use is sufficient for grader mapping.

## Consequences

- The report stays readable for the course audience while keeping rubric terms traceable.
- Writers must remember to introduce each technical term with its English form on first use.
- E drafts the report (per `role-split-and-boundaries.md` - this file stays in local for now)
