# Deduction trace (issue #44, Boundary 3)

`LogicAgent.solve(engine, on_step=...)` records one frozen `DeductionStep` after
each accepted verdict and confirmed reveal, whether or not a callback is present.
`agent.trace` returns these records as a tuple in execution order. Every solve
starts a new trace and numbers its steps from 1. Rejections, stalled or
inconsistent KBs, and a board already solved do not fabricate successful steps.
Accepted steps before an interruption remain available.

The callback receives the same record and the Engine's resulting `PublicState`.
The record is retained before invoking the callback, so a presentation failure
does not erase a verdict the Engine has already accepted. No extra reveal call
or hidden-state read is introduced.

## Plain dict format

Use `griductive.logic.trace.step_to_dict(step)` for a callback record,
`trace_to_dicts(steps)` for any iterable of records, or
`agent.trace_as_dicts()` for the latest solve. All three use the same schema:

```json
{
  "step": 1,
  "active_clue_ids": ["A1"],
  "sat_queries": [
    {"cell": "B1", "assumed": "innocent", "result": "UNSAT"},
    {"cell": "B1", "assumed": "criminal", "result": "SAT"}
  ],
  "verdict": {"cell": "B1", "status": "criminal"},
  "newly_revealed_clue": {
    "id": "B1",
    "kind": "fact",
    "region_cells": ["A2"],
    "status": "innocent",
    "k": null,
    "payload": {}
  },
  "kb_counts": {"primary_vars": 4, "aux_vars": 0, "clause_count": 2}
}
```

Counts **ride inside each step** in the existing `KbCounts` contract. They
describe the pre-verdict KB used for that step, as do `active_clue_ids` and
`sat_queries`. The newly disclosed clue belongs to the next KB, not these counts.
`sat_queries` records the two assumption queries per unresolved cell; the initial
consistency check has no cell/assumption and is not represented by `SatQuery`.
This list is not a benchmark SAT-call counter.

Optional verdict/reveal fields serialize as `null`; sequences become lists.
Extension payloads are copied recursively into plain dictionaries/lists. Invalid
non-data objects or non-string mapping keys fail explicitly rather than being
silently converted to text. Editing an exported dictionary does not modify the
trace or Engine data.

This keeps the frozen shared dataclasses unchanged. GUI/report code can consume
the same dictionaries without duplicating serialization or importing encoder/SAT
details. The work here adds trace storage and export; GUI display and report
writing remain with their respective issues.
