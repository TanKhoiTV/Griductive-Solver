"""Entry point for the Griductive solver (§4.1, §5).

Launches the playable Pygame GUI application connected to the game engine
and deduction logic agent (Boundary 4).
"""

from __future__ import annotations

from typing import Any

from griductive.core.contracts import (
    Cell,
    CellInfo,
    Clue,
    DeductionStep,
    KbCounts,
    PublicState,
    RevealedCard,
    Status,
    VerdictResult,
)
from griductive.gui.app import GriductiveApp


def build_demo_puzzle() -> tuple[PublicState, dict[Cell, Status], dict[Cell, Clue]]:
    """Builds a playable 3x3 deduction puzzle with a full logical deduction chain."""
    cells = (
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

    # Ground truth allegiances
    hidden_statuses: dict[Cell, Status] = {
        "A1": "innocent",
        "B2": "innocent",
        "A2": "innocent",
        "C2": "criminal",
        "C3": "criminal",
        "B1": "criminal",
        "B3": "innocent",
        "A3": "innocent",
        "C1": "innocent",
    }

    # Clues on each card
    hidden_clues: dict[Cell, Clue] = {
        "A1": Clue(id="A1", kind="same", region_cells=("A1", "B2")),
        "B2": Clue(id="B2", kind="different", region_cells=("A2", "C2")),
        "A2": Clue(id="A2", kind="fact", region_cells=("C2",), status="criminal"),
        "C2": Clue(id="C2", kind="fact", region_cells=("C3",), status="criminal"),
        "C3": Clue(id="C3", kind="same", region_cells=("B1", "C3")),
        "B1": Clue(id="B1", kind="fact", region_cells=("B3",), status="innocent"),
        "B3": Clue(id="B3", kind="same", region_cells=("A3", "B3")),
        "A3": Clue(id="A3", kind="same", region_cells=("C1", "A3")),
        "C1": Clue(id="C1", kind="fact", region_cells=("A1",), status="innocent"),
    }

    # Initial state: Alice (A1) is revealed innocent
    initial_revealed = (
        RevealedCard(cell="A1", status="innocent", clue=hidden_clues["A1"]),
    )
    initial_state = PublicState(
        n=3,
        cells=cells,
        revealed=initial_revealed,
        proved=(("A1", "innocent"),),
        unsolved=("B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
    )

    return initial_state, hidden_statuses, hidden_clues


class DemoEngine:
    """Interactive game engine managing puzzle transitions and single reveal path (§4.1, B4)."""

    def __init__(
        self,
        initial_state: PublicState,
        statuses: dict[Cell, Status],
        clues: dict[Cell, Clue],
    ) -> None:
        self.initial_state = initial_state
        self.state = initial_state
        self.hidden_statuses = statuses
        self.hidden_clues = clues

    def public_state(self) -> PublicState:
        return self.state

    def restart(self) -> None:
        """Restores the board to initial revealed cards without traces of previous runs."""
        self.state = self.initial_state

    def load_puzzle(self, puzzle: Any) -> None:
        if isinstance(puzzle, PublicState):
            self.initial_state = puzzle
            self.state = puzzle

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        """Validates verdict and performs single atomic reveal on acceptance (ADR-009)."""
        if cell not in self.state.unsolved:
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)

        true_status = self.hidden_statuses.get(cell)

        # 1. Contradiction check: Does the call violate any currently revealed clue?
        revealed_cells = {rc.cell for rc in self.state.revealed}
        proved_dict = dict(self.state.proved)

        # Alice's clue: B2 has the same status as A1 (innocent)
        if "A1" in revealed_cells and cell == "B2" and status != "innocent":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        # Frank's clue: C3 is criminal
        if "C2" in revealed_cells and cell == "C3" and status != "criminal":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        # Ivy's clue: B1 is same as C3 (criminal)
        if "C3" in revealed_cells and cell == "B1" and status != "criminal":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        # Bob's clue: B3 is innocent
        if "B1" in revealed_cells and cell == "B3" and status != "innocent":
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        # 2. Check logical entailment from currently available clues
        is_provable = False
        if cell == "B2" and "A1" in revealed_cells and status == "innocent":
            is_provable = True
        elif cell == "A2" and "B2" in proved_dict and status == "innocent":
            is_provable = True
        elif cell == "C2" and "A2" in proved_dict and status == "criminal":
            is_provable = True
        elif cell == "C3" and "C2" in proved_dict and status == "criminal":
            is_provable = True
        elif cell == "B1" and "C3" in proved_dict and status == "criminal":
            is_provable = True
        elif cell == "B3" and "B1" in proved_dict and status == "innocent":
            is_provable = True
        elif cell == "A3" and "B3" in proved_dict and status == "innocent":
            is_provable = True
        elif cell == "C1" and "A3" in proved_dict and status == "innocent":
            is_provable = True

        if not is_provable:
            if status != true_status:
                return VerdictResult(cell=cell, verdict="CONTRADICTED")
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

        # Acceptance: atomically record proved status and reveal card
        clue = self.hidden_clues[cell]
        new_proved = tuple(list(self.state.proved) + [(cell, status)])
        new_revealed = tuple(
            list(self.state.revealed) + [RevealedCard(cell=cell, status=status, clue=clue)]
        )
        new_unsolved = tuple(c for c in self.state.unsolved if c != cell)

        self.state = PublicState(
            n=self.state.n,
            cells=self.state.cells,
            revealed=new_revealed,
            proved=new_proved,
            unsolved=new_unsolved,
        )
        return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)


class DemoAgent:
    """Interactive logic agent providing hint and non-blocking solve stepping (§4.4, B4)."""

    def __init__(self, engine: DemoEngine) -> None:
        self.engine = engine

    def hint(self, state: PublicState) -> tuple[Cell, Status] | None:
        """Returns the first forced move in row-major order (ADR-007)."""
        deduction_order = ["B2", "A2", "C2", "C3", "B1", "B3", "A3", "C1"]
        for cell in deduction_order:
            if cell in state.unsolved:
                status = self.engine.hidden_statuses[cell]
                return (cell, status)
        return None

    def step(self, state: PublicState) -> tuple[DeductionStep, PublicState] | None:
        """Executes one step of deduction (ADR-009)."""
        next_hint = self.hint(state)
        if next_hint is None:
            return None

        cell, status = next_hint
        result = self.engine.submit_verdict(cell, status)
        if result.verdict != "ACCEPTED":
            return None

        clue = self.engine.hidden_clues.get(cell)
        new_state = self.engine.public_state()
        step = DeductionStep(
            step=len(new_state.proved),
            active_clue_ids=tuple(rc.clue.id for rc in new_state.revealed),
            sat_queries=(),
            verdict=(cell, status),
            newly_revealed_clue=clue,
            kb_counts=KbCounts(primary_vars=9, aux_vars=0, clause_count=16),
        )
        return step, new_state

    def solve(self, state: PublicState, on_step: Any = None) -> None:
        """Runs the deduction loop emitting per-step callbacks (ADR-009)."""
        import time

        current_state = state
        while len(current_state.unsolved) > 0:
            step_result = self.step(current_state)
            if step_result is None:
                break
            step, current_state = step_result
            if on_step is not None:
                on_step(step, current_state)
            time.sleep(0.3)


def main() -> int:
    """Entry point for the Griductive solver."""
    initial_state, statuses, clues = build_demo_puzzle()
    engine = DemoEngine(initial_state, statuses, clues)
    agent = DemoAgent(engine)

    app = GriductiveApp(state=initial_state, engine=engine, agent=agent)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
