# Griductive Solver

Solver for Griductive, a grid-deduction puzzle where a verdict is accepted only when the clues
already force it. Propositional logic, CNF encoding, a hand-written DPLL solver and a deduction
agent. CSC14003 Introduction to Artificial Intelligence, Project 2.

## Status

Complete (CSC14003 Project 2 — Griductive Solver). Includes the frozen contract and strict ADR-003
puzzle loader (`core`), automatic CNF encoder with six core templates plus two ADR-004 extensions
(`count_compare`, `compound`), hand-written DPLL SAT solver (ADR-006), no-guess deduction agent
with uniqueness check and trace (`logic`), median-of-3 benchmark harness (`bench`), Graphic Realism
Pygame GUI (`gui`), compiled LaTeX report (`Report/main.pdf`), and submission packager (`tools`).

## Read this first

- [`docs/role-split-and-boundaries.md`](docs/role-split-and-boundaries.md): the spec, the role split,
  and the six interface boundaries. Every issue cites a clause here.
- [`docs/decisions/`](docs/decisions/README.md): the ADRs, one per delegated decision.
- [`CREDITS.md`](CREDITS.md): where each puzzle came from. A puzzle with no row there is not
  committed.

## Layout

```
Source/
  main.py                 entry point (§5 requires it)
  griductive/
    core/                 engine, puzzle loader, PublicState     (role A)
    logic/                encoder, DPLL, deduction agent         (roles C, D, E)
    bench/                experiments harness                    (role D)
    gui/                  interface                              (role B)
tests/                    contract tests and unit tests
tools/                    verify_submission.py and other tooling
Report/                   LaTeX source, figures, tables
docs/                     spec and ADRs
```

Import direction is one way: `core` ← `logic` ← `bench` ← `gui`. The contract tests enforce it, so
`logic` cannot import `bench`, and nothing outside `bench/` may use `tracemalloc`.

## Running

```sh
python -m venv .venv && .venv/Scripts/activate      # Windows; use source .venv/bin/activate on POSIX
pip install -r requirements.txt

python Source/main.py
pytest -q
ruff check .
python tools/verify_submission.py .
```

## Contributing

Work on a branch, PR into `main`, one concern per PR. Run `pytest -q` and `ruff check .` before
pushing. Put each `Closes #n` on its own line, since a comma-separated list closes only the first.
See `docs/role-split-and-boundaries.md` for the boundaries and who owns which clause.
