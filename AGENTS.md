# Agent Instructions — Griductive Solver

This file guides AI coding agents and contributors working in this repository.

---

## 1. Key Reference Documents

Read the relevant reference before making changes:

- **`docs/gui-structure.md`** — Complete structural map of the GUI (`Source/griductive/gui/`, `Source/main.py`, layout geometry, components, shortcuts, Boundary 4 contracts, and GUI tests).
- **`DESIGN.md`** — Visual design system for the GUI (Graphic Realism theme, color tokens, Google Fonts typography, UI component specs, and 60 FPS Pygame animation rules).
- **`docs/role-split-and-boundaries.md`** — Authoritative specification, grading rubric, role ownership, and interface boundaries (Boundaries 1–6).
- **`CONTRIBUTING.md`** — Git workflow, Conventional Commits, import hierarchy, and CI checks.
- **`docs/decisions/`** — Architecture Decision Records (ADRs), including `ADR-002-gui-stack.md`, `ADR-007-hint-strategy.md`, and `ADR-009-auto-solve.md`.

---

## 2. GUI Structure & Design Synchronization Rules (Mandatory)

1. **Read before editing:** Before modifying anything in `Source/griductive/gui/`, `Source/main.py`, or `tests/test_gui_*.py`, read `docs/gui-structure.md` to understand the existing component architecture, layout geometry, and Boundary 4 contracts.
2. **Update `docs/gui-structure.md` on every GUI change:** Whenever code changes affect the GUI — including adding, renaming, moving, or removing modules, classes, public methods, theme/layout constants, screen regions, controls, keyboard shortcuts, engine/agent wiring in `Source/main.py`, or GUI test files — **you MUST update `docs/gui-structure.md` in the same branch/PR** so it always reflects the actual codebase.
3. **Cross-check and sync `DESIGN.md` when relevant:** Whenever designing, styling, or updating GUI visuals — colors, theme tokens, typography/fonts, component layout, visual motifs, or animations — **consult `DESIGN.md`** to keep the visual language consistent. If implementation constraints or intentional design refinements require changing tokens, layout details, font choices, or animation behavior, **update `DESIGN.md` back** in the same branch/PR so the design spec and implementation remain in sync.
4. Do not leave `docs/gui-structure.md` or `DESIGN.md` stale or out of sync with the implementation.

---

## 3. Architectural & Boundary Rules

- **One-way import direction:** `core` ← `logic` ← `bench` ← `gui`. Never invert this dependency order.
- **Boundary 4 (GUI isolation):**
  - Render strictly from `PublicState`; never inspect hidden statuses or unrevealed clues.
  - Only make coarse calls into the Engine (`public_state()`, `submit_verdict()`, `restart()`, `load_puzzle()`) and Agent (`hint()`, `step()`, `solve(..., on_step=...)`).
  - Never construct CNF clauses, invoke DPLL, or parse clue grammar inside `Source/griductive/gui/` (highlight regions come directly from `Clue.region_cells`).
  - Follow the **single reveal path** (ADR-009): do not call a separate reveal method after an accepted verdict or Auto Solve step.
- **Frozen contracts:** Do not alter frozen types in `Source/griductive/core/contracts.py` outside their owning issue.
- **Import root:** `Source/` is the single import root configured via `pytest.ini`. Do not add a `conftest.py` or mutate `sys.path` inside source modules.

---

## 4. Verification Before Pushing

Run all three checks (same as CI on Python 3.11 / 3.12):

```sh
pytest -q
ruff check .
python tools/verify_submission.py .
```

- Follow Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`).
- Keep PRs focused (**one concern per PR**) and put each `Closes #n` on its own line.
