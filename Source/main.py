"""Entry point for the Griductive solver.

Nothing is wired yet. Issue #1 freezes the contract in ``core/contracts.py``, then this
file connects the engine to the interface; issue #29 requires ``Source/main.py`` to exist
in the submission archive (§5).

Run it with ``python Source/main.py`` from the repository root.
"""

from __future__ import annotations


def main() -> int:
    """Placeholder until the engine and the GUI land."""
    print("Griductive solver: scaffolding only, no engine yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
