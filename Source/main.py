"""Entry point for the Griductive solver.

Nothing is wired yet. Issue #1 freezes the contract in ``core/contracts.py``, then this
file connects the engine to the interface; issue #29 requires ``Source/main.py`` to exist
in the submission archive (§5).

Run it with ``python Source/main.py`` from the repository root.
"""

from __future__ import annotations


def main() -> int:
    """Entry point for the Griductive solver."""
    import sys

    if "--demo" in sys.argv:
        from griductive.core.contracts import CellInfo, Clue, PublicState, RevealedCard, Status
        from griductive.gui.app import GriductiveApp

        sample_cells = (
            CellInfo("A1", "Alice", "Doctor"),
            CellInfo("B1", "Bob", "Judge"),
            CellInfo("C1", "Charlie", "Merchant"),
            CellInfo("A2", "David", "Blacksmith"),
            CellInfo("B2", "Emma", "Scholar"),
            CellInfo("C2", "Frank", "Guard"),
            CellInfo("A3", "Grace", "Farmer"),
            CellInfo("B3", "Henry", "Baker"),
            CellInfo("C3", "Ivy", "Innkeeper"),
        )
        sample_revealed = (
            RevealedCard(
                "A1",
                Status.KNIGHT,
                Clue(
                    id="c_a1",
                    source="A1",
                    kind="same",
                    targets=("A1", "B2"),
                    raw_text="Alice and Emma share the same allegiance.",
                ),
            ),
            RevealedCard(
                "B1",
                Status.KNAVE,
                Clue(
                    id="c_b1",
                    source="B1",
                    kind="fact",
                    targets=("C3",),
                    parameters={"status": "KNAVE"},
                    raw_text="Ivy is a knave.",
                ),
            ),
        )
        sample_state = PublicState(
            n=3,
            cells=sample_cells,
            revealed=sample_revealed,
            proved=(("A1", Status.KNIGHT), ("B1", Status.KNAVE)),
            unsolved=("C1", "A2", "B2", "C2", "A3", "B3", "C3"),
        )

        app = GriductiveApp(sample_state)
        app.run()
        return 0

    print("Griductive solver: scaffolding only, no engine yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
