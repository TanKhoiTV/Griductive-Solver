# ADR-010: Extension region resolution

## Status

Proposed

## Date

2026-11-21

## Context

ADR-003 fixes the puzzle schema and puts region resolution in the loader so no
consumer re-implements the grammar. It also says an extension payload rides
through untouched and adding an extension never edits the loader. That worked
while every extension referenced at most one region: the loader could resolve the
optional `region` field and leave the rest opaque.

Issue #40 adds the first ADR-004 extension, regional count comparison
(`count(region A) = count(region B)`). It needs two regions resolved
independently. Leaving the second region raw would force the encoder and
semantic evaluator to parse ADR-003's region grammar, which ADR-003 explicitly
forbids. The loader's current hook cannot do this: `EXTENSIONS` validators
receive only `(raw, source)`, and `_build_clue` resolves only the field spelled
`region`.

There is a second constraint. `core` may not import `logic` (`CONTRIBUTING.md`),
and `GameEngine.load_puzzle()` calls the loader directly. An extension schema
that only becomes valid after a `logic` import would make puzzle loading depend
on import order. Registration must therefore live in `core`.

## Decision

- Extension schemas are registered in `core`, in an `EXTENSIONS` table that the
  loader owns. Loading a puzzle never imports `logic`.
- A registration names the extension kind, validates its non-region fields, and
  declares which fields are regions.
- A registration may also provide a post-resolution validator. The loader calls
  it after resolving every declared region, so an extension can check invariants
  such as a one-cell guard or `k <= |body|`.
- The loader resolves every declared region field once, using ADR-003's four
  region spellings and its error keys.
- For each declared region field `name`, the loader adds a resolved cell tuple
  under `name + "_cells"` in `Clue.payload`. The raw field stays in `payload` so
  the clue view and trace can display what the puzzle file said.
- `Clue.region_cells` is the row-major union of the resolved region fields. This
  is the tuple the GUI highlights (Boundary 4); it is not a partition and may
  collapse overlapping cells.
- Encoders and semantic evaluators read the resolved `*_cells` tuples. They do
  not read the raw region objects and do not parse region grammar.
- The first registration is `count_compare`, with region fields `left` and
  `right`. Its clue payload therefore exposes `left_cells` and `right_cells`.

Example:

```json
{
  "type": "count_compare",
  "left":  {"type": "row", "index": 1},
  "right": {"type": "column", "letter": "B"}
}
```

resolves to:

```python
Clue(
    kind="count_compare",
    region_cells=("A1", "B1", "C1", "D1", "B2", "B3", "B4"),
    payload={
        "left":  {"type": "row", "index": 1},
        "right": {"type": "column", "letter": "B"},
        "left_cells":  ("A1", "B1", "C1", "D1"),
        "right_cells": ("B1", "B2", "B3", "B4"),
    },
)
```

The duplicate `B1` in `left_cells` and `right_cells` is intentional: the
encoder subtracts the intersection before building clauses (issue #40), while
`region_cells` carries the union only for highlighting.

## Alternatives Considered

### Require explicit cell lists for extension regions

- **Pros:** no loader change; payload stays opaque and ADR-003's promise holds.
- **Cons:** authors must spell out rows and columns by hand, the schema becomes
  asymmetric, and a typo is a silent wrong region rather than a loader error.
- **Rejected:** the format exists to make hand-authored puzzles readable and
  checked; this trades both away to avoid a small loader hook.

### Hard-code `count_compare` in the loader

- **Pros:** the smallest code change and no registration design.
- **Cons:** every later extension with regions edits the loader again, which is
  exactly the coupling ADR-003 tried to avoid, and the core layer learns about a
  specific extension's fields.
- **Rejected:** a generic region-declaration hook costs little more and #41 can
  reuse it.

### Let the encoder and evaluator parse region objects

- **Pros:** the loader and its tests stay untouched.
- **Cons:** the same grammar lives in three places and can disagree; ADR-003
  records this as the integration defect it explicitly rejects.
- **Rejected:** region resolution has one owner.

### Register extension schemas from `logic`

- **Pros:** keeps schema and encoding code together.
- **Cons:** `core` cannot import `logic`, so `GameEngine.load_puzzle()` would
  depend on whether something imported `logic` first.
- **Rejected:** puzzle loading must not depend on import order.

## Consequences

- This supersedes ADR-003's statement that an extension payload rides through
  untouched and that adding an extension never edits the loader. The raw fields
  still ride through, but the loader now adds resolved companion fields for
  regions.
- `Clue.payload` gains loader-derived `*_cells` entries. Its dataclass shape does
  not change; consumers that only display raw fields are unaffected.
- Issue #40 adds the `count_compare` registration, the `left_cells` /
  `right_cells` payload, and loader tests for overlapping and disjoint regions.
  Issue #41 reuses the same hook with the `compound` registration, whose
  `guard` and `body` regions resolve to `guard_cells` and `body_cells`; the guard
  must resolve to exactly one cell.
- The GUI still reads only `Clue.region_cells`, so Boundary 4 is unchanged.
- A malformed extension region is a `PuzzleError` keyed to the extension's field,
  just like a core clue's `region`.
