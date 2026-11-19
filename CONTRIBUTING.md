# Contributing

## The rules live elsewhere

`docs/role-split-and-boundaries.md` is the rule source: the grading criteria, the role split, the six
interface boundaries, and the contract tests. Every issue cites a clause there. A clause changes when
its owner changes it, in the issue that owns it, not in passing.

## Workflow

- Work on a branch, PR into `main`, **one concern per PR**.
- Put each `Closes #n` on its own line. A comma-separated list closes only the first one.
- Nothing frozen changes without the issue that owns that clause.
- Commit messages follow Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`.

## Before pushing

```sh
pytest -q
ruff check .
python tools/verify_submission.py .     # once issue #5 lands
```

CI runs the same three on Python 3.11 and 3.12, for every PR. **There is no branch protection on this
plan**, so a red run does not block the merge button. Check it before you merge; that is the whole
guarantee.

## Layout

`Source/` is the single import root and `pytest.ini` is the one place that puts it on `sys.path`. Do
not add a `conftest.py` that does it again, and do not touch `sys.path` from a module.
`pyrightconfig.json` repeats the same root for the type checker, which cannot read `pytest.ini`; it
is editor-side only and is not part of CI.

Import direction is one way: `core` ← `logic` ← `bench` ← `gui`. Where code sits is part of the
contract, and the test suite in `#2` asserts it.

```
Source/main.py              entry point
Source/griductive/core/     engine, puzzle loader, PublicState      (A)
Source/griductive/logic/    encoder, DPLL, deduction agent          (C, D, E)
Source/griductive/bench/    experiments harness                     (D)
Source/griductive/gui/      interface                               (B)
tests/                      contract tests and unit tests
docs/decisions/             one ADR per delegated decision
```

## Decisions

Do not settle a delegated decision in a review thread. Write the ADR: one file, one PR, six headings,
per `docs/decisions/README.md`. The ADR is where the reasoning survives; the issue is where its
status lives.

## Reviewers

`.github/CODEOWNERS` routes each path to the person who owns that clause. It is advisory, so add the
reviewer yourself if it does not happen.
