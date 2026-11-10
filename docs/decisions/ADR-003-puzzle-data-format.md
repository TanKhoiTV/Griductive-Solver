# ADR-003: puzzle data format

## Status

Proposed. Accepted once C, B and D confirm they can code against it (see the pull request).

## Date

2026-11-09

## Context

Boundary 6 in `docs/role-split-and-boundaries.md` fixes the puzzle schema but leaves three
spellings open. Each is read by more than one module, so leaving them to whoever writes the loader
first means the encoder, the GUI and the puzzle authoring tool each learn a slightly different
shape and discover it at integration.

- **`face_up`.** An explicit list of cell ids, or a boolean on each cell?
- **Cell id.** Which spelling names a cell?
- **Region.** How is a row, a column, the neighbours of a cell, or an explicit list written?

The constraints come from the spec: §2.1 fixes the coordinate system (columns lettered left to
right, rows numbered top to bottom, so `C2` is column C, row 2) and requires characters to be
ordered alphabetically by display name. §3.2 fixes the six clue templates and the four region
kinds. §2.1 also says the neighbours of a cell exclude the cell itself.

## Decision

### Cell id

`ColumnLetter + RowNumber`, uppercase, no separator: `A1`, `C2`, `E5`. Columns are lettered from
`A`, rows numbered from `1`.

This is §2.1's own spelling, so a reader of the report, the puzzle file and the GUI sees one name
for one thing.

### `face_up`

An explicit list of cell ids.

```json
"face_up": ["A1", "B2"]
```

A boolean on each cell would make the cell list and the face-up set two sources of one truth, and
they can disagree. A list cannot disagree with itself. It also makes the initial public state
obvious: the face-up cards are exactly what the engine reveals at load, forming `KB_0` (§2.1).

### Region

Four spellings, one per region kind in §3.2:

```json
{"type": "row",       "index": 2}
{"type": "column",    "letter": "C"}
{"type": "neighbors", "cell": "C2"}
{"type": "cells",     "cells": ["A1", "B2", "D4"]}
```

Rows use the integer from §2.1 and columns use the letter, because that is how the spec names them
and how the GUI will label the grid. `neighbors` excludes the cell itself, per §2.1, so an interior
cell has eight and a corner has three.

**The loader resolves a region to its member cells**, in row-major order. Nothing downstream
re-implements the region grammar: the encoder receives cells, and the GUI receives cells to
highlight (Boundary 4). This is the same rule as Project 1's stage loader, which derived everything
the grid already stated so no consumer could disagree with it.

### Clue

```json
{"type": "fact",      "cell": "C2", "status": "criminal"}
{"type": "same",      "a": "C2", "b": "D3"}
{"type": "different", "a": "C2", "b": "D3"}
{"type": "exactly",   "k": 2, "region": {"type": "row", "index": 2}}
{"type": "at_least",  "k": 1, "region": {"type": "neighbors", "cell": "C2"}}
{"type": "at_most",   "k": 1, "region": {"type": "cells", "cells": ["A1", "B2"]}}
```

`status` is `"criminal"` or `"innocent"`, lowercase. `k` is an integer with `0 <= k <= |R|` (§3.2),
and `NO` is spelled as `{"type": "exactly", "k": 0, ...}`.

An extension carries its own `type` and its own fields. ADR-004 names the two we implement; the
loader carries an extension payload through untouched, so adding one never edits the loader.

### Display names are unique within a puzzle

The primary variable order is alphabetical by display name (§2.1), which is only a total order if
no two characters share a name. The loader rejects a duplicate. Nothing else about the names or the
professions carries meaning (§2.1).

## Alternatives Considered

### `face_up` as a boolean on each cell

- **Pros:** shorter in the file, and one less list to keep in step with `cells`.
- **Cons:** makes the cell list and the face-up set two sources of one truth, so a puzzle can be
  internally inconsistent in a way no test looks for.
- **Rejected:** a list cannot disagree with itself, and a list makes "which cards start revealed" a
  read rather than a scan.

### Numeric columns, `1` for A

- **Pros:** consistent with rows, and one character shorter per cell id.
- **Cons:** §2.1 letters the columns, the GUI labels them with letters, and cell ids are shown to a
  player.
- **Rejected:** it would make a cell read as `2,3` rather than `C2`, and `C2` is the string the
  report, the puzzle files and the discussion will use most.

### Region as a resolved cell list only, with no `type`

- **Pros:** the most minimal spelling, since the loader resolves it to cells anyway.
- **Cons:** writing `A1,B1,C1` for a row is exactly how a hand-authored puzzle acquires a typo, and
  the report's derivations read worse against a hand-listed row than against `{"type": "row",
  "index": 2}`.
- **Rejected:** longer files are cheaper than wrong files, and the region kind is what the report
  argues about.

### Leaving region resolution to each consumer

- **Pros:** no loader logic, and each consumer reads the file directly.
- **Cons:** three modules implement one grammar, and they can disagree without any one of them
  being wrong on its own terms.
- **Rejected:** this is the shape of bug Project 1 recorded with `bridge_state` versus bridge
  wiring, where two modules derived one fact differently and the defect surfaced only at
  integration.

## Consequences

- Every puzzle file is longer than the boolean spelling. Accepted: they are written once each.
- The encoder receives cells, not regions, so it cannot index a row wrong. It also means the encoder
  cannot report "row 2 is over-constrained"; the loader names the region in its error instead.
- The GUI gets `region_cells` for free from the loader, which is what Boundary 4 asks for.
- A duplicate display name is a load error, not a silent tie-break.
- Adding an extension does not change the schema. ADR-004 decides which two, and the payload rides
  through the loader verbatim.
- The loader (#3) cites this ADR where it resolves a region, so the grammar's reason travels with
  the code that implements it.
