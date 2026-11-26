"""Entry point for the Griductive solver (§4.1, §5).

Launches the playable Pygame GUI application connected to the official game engine
(Role A) and logic agent (Role E) when available on ``main``. While those modules are
under development, loads ADR-003 JSON puzzles from ``Source/griductive/core/puzzles/``
through a self-contained fallback runtime adhering strictly to Boundary 4.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pygame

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
    row_major_order,
)
from griductive.gui.app import GriductiveApp
from griductive.gui.overlays import PuzzleOption

PUZZLES_DIR: Path = Path(__file__).resolve().parent / "griductive" / "core" / "puzzles"
CAMPAIGN_PUZZLES_DIR: Path = PUZZLES_DIR / "campaign"


@dataclass(frozen=True)
class LoadedPuzzle:
    """Validated puzzle bundle parsed from an ADR-003 JSON file."""

    puzzle_id: str
    title: str
    subtitle: str
    n: int
    initial_state: PublicState
    hidden_statuses: dict[Cell, Status]
    hidden_clues: dict[Cell, Clue]
    source_path: Path


def _cell_coords(cell: Cell) -> tuple[int, int]:
    """Parses a cell id such as ``'C2'`` into 0-based ``(col, row)`` indices."""
    col = ord(cell[0].upper()) - ord("A")
    row = int(cell[1:]) - 1
    return col, row


def _sort_row_major(cells: set[Cell] | list[Cell] | tuple[Cell, ...]) -> tuple[Cell, ...]:
    """Returns unique cell ids sorted in row-major order (ADR-003, §2.2)."""
    return tuple(sorted(set(cells), key=lambda cid: (_cell_coords(cid)[1], _cell_coords(cid)[0])))


def _resolve_region(region: dict[str, Any], n: int) -> tuple[Cell, ...]:
    """Resolves an ADR-003 region dict into a row-major tuple of cell ids."""
    valid_cells = set(row_major_order(n))
    rtype = str(region.get("type", "")).lower()

    if rtype == "row":
        idx = int(region["index"])
        if not (1 <= idx <= n):
            raise ValueError(f"Row index out of bounds for {n}x{n} board: {idx}")
        return tuple(f"{chr(ord('A') + c)}{idx}" for c in range(n))

    if rtype == "column":
        letter = str(region["letter"]).upper()
        col_idx = ord(letter) - ord("A")
        if len(letter) != 1 or not (0 <= col_idx < n):
            raise ValueError(f"Column letter out of bounds for {n}x{n} board: {letter!r}")
        return tuple(f"{letter}{r}" for r in range(1, n + 1))

    if rtype == "neighbors":
        center = str(region["cell"]).upper()
        if center not in valid_cells:
            raise ValueError(f"Neighbor center cell out of bounds: {center!r}")
        c0, r0 = _cell_coords(center)
        nbrs: list[Cell] = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nc, nr = c0 + dc, r0 + dr
                if 0 <= nc < n and 0 <= nr < n:
                    nbrs.append(f"{chr(ord('A') + nc)}{nr + 1}")
        return _sort_row_major(nbrs)

    if rtype == "cells":
        raw_cells = [str(c).upper() for c in region.get("cells", ())]
        if not raw_cells or any(c not in valid_cells for c in raw_cells):
            raise ValueError(f"Invalid explicit region cells: {raw_cells!r}")
        return _sort_row_major(raw_cells)

    raise ValueError(f"Unsupported ADR-003 region type: {rtype!r}")


def _parse_clue(cell_id: Cell, raw_clue: dict[str, Any], n: int) -> Clue:
    """Resolves one ADR-003 clue object into a frozen ``Clue`` contract instance."""
    kind = str(raw_clue.get("type", "")).lower()
    valid_cells = set(row_major_order(n))

    if kind == "fact":
        target = str(raw_clue["cell"]).upper()
        status = str(raw_clue["status"]).lower()
        if target not in valid_cells or status not in ("criminal", "innocent"):
            raise ValueError(f"Invalid fact clue on {cell_id}: {raw_clue!r}")
        return Clue(id=cell_id, kind="fact", region_cells=(target,), status=status)  # type: ignore[arg-type]

    if kind in ("same", "different"):
        cell_a = str(raw_clue["a"]).upper()
        cell_b = str(raw_clue["b"]).upper()
        if cell_a not in valid_cells or cell_b not in valid_cells:
            raise ValueError(f"Invalid {kind} clue on {cell_id}: {raw_clue!r}")
        return Clue(id=cell_id, kind=kind, region_cells=_sort_row_major((cell_a, cell_b)))

    if kind in ("exactly", "at_least", "at_most"):
        region_cells = _resolve_region(raw_clue["region"], n)
        k = int(raw_clue["k"])
        if not (0 <= k <= len(region_cells)):
            raise ValueError(f"Clue k={k} out of bounds for region {region_cells} on {cell_id}")
        return Clue(id=cell_id, kind=kind, region_cells=region_cells, k=k)

    # Extension clues carry payload verbatim per ADR-003 & ADR-004
    payload = {key: val for key, val in raw_clue.items() if key != "type"}
    raw_region = raw_clue.get("region")
    region_cells = _resolve_region(raw_region, n) if isinstance(raw_region, dict) else (cell_id,)
    return Clue(id=cell_id, kind=kind, region_cells=region_cells, payload=payload)


def load_puzzle_file(path: Path) -> LoadedPuzzle:
    """Loads and validates a puzzle JSON file adhering to ADR-003."""
    data = json.loads(path.read_text(encoding="utf-8"))
    n = int(data["n"])
    if n < 2:
        raise ValueError(f"Puzzle grid size must be >= 2, got {n}")

    expected_order = row_major_order(n)
    expected_set = set(expected_order)

    raw_cells = data["cells"]
    if len(raw_cells) != len(expected_order):
        raise ValueError(
            f"Puzzle {path.name} expected {len(expected_order)} cells, found {len(raw_cells)}"
        )

    cell_map: dict[Cell, CellInfo] = {}
    hidden_statuses: dict[Cell, Status] = {}
    hidden_clues: dict[Cell, Clue] = {}
    seen_names: set[str] = set()

    for entry in raw_cells:
        cid = str(entry["id"]).upper()
        if cid not in expected_set or cid in cell_map:
            raise ValueError(f"Invalid or duplicate cell id {cid!r} in {path.name}")
        name = str(entry["name"]).strip()
        if not name or name in seen_names:
            raise ValueError(f"Duplicate or empty display name {name!r} in {path.name}")
        seen_names.add(name)

        status = str(entry["status"]).lower()
        if status not in ("criminal", "innocent"):
            raise ValueError(f"Invalid status {status!r} for {cid} in {path.name}")
        st: Status = "criminal" if status == "criminal" else "innocent"

        cell_map[cid] = CellInfo(id=cid, name=name, profession=str(entry["profession"]).strip())
        hidden_statuses[cid] = st
        hidden_clues[cid] = _parse_clue(cid, entry["clue"], n)

    face_up_raw = [str(cid).upper() for cid in data["face_up"]]
    if not face_up_raw or any(cid not in expected_set for cid in face_up_raw):
        raise ValueError(f"Invalid face_up list in {path.name}: {face_up_raw!r}")
    face_up = _sort_row_major(face_up_raw)
    face_up_set = set(face_up)

    cells_tuple = tuple(cell_map[cid] for cid in expected_order)
    initial_revealed = tuple(
        RevealedCard(cell=cid, status=hidden_statuses[cid], clue=hidden_clues[cid])
        for cid in face_up
    )
    initial_proved: tuple[tuple[Cell, Status], ...] = tuple(
        (cid, hidden_statuses[cid]) for cid in face_up
    )
    initial_unsolved = tuple(cid for cid in expected_order if cid not in face_up_set)

    initial_state = PublicState(
        n=n,
        cells=cells_tuple,
        revealed=initial_revealed,
        proved=initial_proved,
        unsolved=initial_unsolved,
    )

    puzzle_id = str(data.get("id") or path.stem)
    title = str(data.get("name") or path.stem.replace("_", " ").upper())
    subtitle = f"ARCHIVE // {n * n} CELLS"

    return LoadedPuzzle(
        puzzle_id=puzzle_id,
        title=title,
        subtitle=subtitle,
        n=n,
        initial_state=initial_state,
        hidden_statuses=hidden_statuses,
        hidden_clues=hidden_clues,
        source_path=path,
    )


def _clue_consistent(clue: Clue, assignment: dict[Cell, bool]) -> bool:
    """Checks partial consistency of a single core clue (True = criminal, False = innocent)."""
    kind = clue.kind
    region = clue.region_cells

    if kind == "fact":
        target = region[0]
        if target not in assignment:
            return True
        expected = clue.status == "criminal"
        return assignment[target] == expected

    if kind == "same":
        c1, c2 = region[0], region[1]
        if c1 in assignment and c2 in assignment:
            return assignment[c1] == assignment[c2]
        return True

    if kind == "different":
        c1, c2 = region[0], region[1]
        if c1 in assignment and c2 in assignment:
            return assignment[c1] != assignment[c2]
        return True

    if kind in ("exactly", "at_least", "at_most") and clue.k is not None:
        assigned_true = 0
        unassigned = 0
        for cid in region:
            val = assignment.get(cid)
            if val is None:
                unassigned += 1
            elif val:
                assigned_true += 1
        min_true = assigned_true
        max_true = assigned_true + unassigned
        if kind == "exactly":
            return min_true <= clue.k <= max_true
        if kind == "at_least":
            return max_true >= clue.k
        return min_true <= clue.k

    return True


def _propagate_clues(clues: tuple[Clue, ...], assignment: dict[Cell, bool]) -> bool:
    """Applies deterministic constraint propagation; returns False on conflict."""
    changed = True
    while changed:
        changed = False
        for clue in clues:
            kind = clue.kind
            region = clue.region_cells

            if kind == "fact":
                target = region[0]
                expected = clue.status == "criminal"
                cur = assignment.get(target)
                if cur is None:
                    assignment[target] = expected
                    changed = True
                elif cur != expected:
                    return False

            elif kind == "same":
                c1, c2 = region[0], region[1]
                v1, v2 = assignment.get(c1), assignment.get(c2)
                if v1 is not None and v2 is None:
                    assignment[c2] = v1
                    changed = True
                elif v2 is not None and v1 is None:
                    assignment[c1] = v2
                    changed = True
                elif v1 is not None and v2 is not None and v1 != v2:
                    return False

            elif kind == "different":
                c1, c2 = region[0], region[1]
                v1, v2 = assignment.get(c1), assignment.get(c2)
                if v1 is not None and v2 is None:
                    assignment[c2] = not v1
                    changed = True
                elif v2 is not None and v1 is None:
                    assignment[c1] = not v2
                    changed = True
                elif v1 is not None and v2 is not None and v1 == v2:
                    return False

            elif kind in ("exactly", "at_least", "at_most") and clue.k is not None:
                assigned_true = 0
                free: list[Cell] = []
                for cid in region:
                    val = assignment.get(cid)
                    if val is None:
                        free.append(cid)
                    elif val:
                        assigned_true += 1
                min_true = assigned_true
                max_true = assigned_true + len(free)

                if kind == "exactly":
                    if not (min_true <= clue.k <= max_true):
                        return False
                    if free and assigned_true == clue.k:
                        for cid in free:
                            assignment[cid] = False
                        changed = True
                    elif free and max_true == clue.k:
                        for cid in free:
                            assignment[cid] = True
                        changed = True
                elif kind == "at_least":
                    if max_true < clue.k:
                        return False
                    if free and max_true == clue.k:
                        for cid in free:
                            assignment[cid] = True
                        changed = True
                elif kind == "at_most":
                    if min_true > clue.k:
                        return False
                    if free and assigned_true == clue.k:
                        for cid in free:
                            assignment[cid] = False
                        changed = True
    return True


def _is_kb_satisfiable(
    state: PublicState,
    extra: tuple[tuple[Cell, Status], ...] = (),
) -> bool:
    """Checks whether ``PublicState`` clues + proved verdicts + ``extra`` are satisfiable."""
    clues = tuple(rc.clue for rc in state.revealed)
    assignment: dict[Cell, bool] = {}

    for cid, status in state.proved:
        val = status == "criminal"
        if cid in assignment and assignment[cid] != val:
            return False
        assignment[cid] = val

    for cid, status in extra:
        val = status == "criminal"
        if cid in assignment and assignment[cid] != val:
            return False
        assignment[cid] = val

    all_cells = row_major_order(state.n)

    def _search(cur: dict[Cell, bool]) -> bool:
        if not _propagate_clues(clues, cur):
            return False
        # Pick first unassigned cell that participates in an active clue, else any unassigned cell
        remaining = [cid for cid in all_cells if cid not in cur]
        if not remaining:
            return all(_clue_consistent(clue, cur) for clue in clues)

        clue_cells = {cid for clue in clues for cid in clue.region_cells}
        branch_cell = next((cid for cid in remaining if cid in clue_cells), remaining[0])

        for candidate in (True, False):
            nxt = dict(cur)
            nxt[branch_cell] = candidate
            if _search(nxt):
                return True
        return False

    return _search(assignment)


class DemoEngine:
    """Fallback interactive engine evaluating verdicts via true entailment over PublicState."""

    def __init__(
        self,
        initial_state: PublicState,
        statuses: dict[Cell, Status],
        clues: dict[Cell, Clue],
    ) -> None:
        self.initial_state = initial_state
        self.state = initial_state
        self.hidden_statuses = dict(statuses)
        self.hidden_clues = dict(clues)

    @classmethod
    def from_loaded_puzzle(cls, puzzle: LoadedPuzzle) -> DemoEngine:
        """Constructs a ``DemoEngine`` directly from a ``LoadedPuzzle``."""
        return cls(
            initial_state=puzzle.initial_state,
            statuses=puzzle.hidden_statuses,
            clues=puzzle.hidden_clues,
        )

    def public_state(self) -> PublicState:
        return self.state

    def restart(self) -> None:
        """Restores the board to initial revealed cards without traces of previous runs."""
        self.state = self.initial_state

    def load_puzzle(self, puzzle: Any) -> None:
        """Loads a ``LoadedPuzzle``, ``Path``, or ``PublicState`` into the engine."""
        if isinstance(puzzle, Path):
            puzzle = load_puzzle_file(puzzle)

        if isinstance(puzzle, LoadedPuzzle):
            self.initial_state = puzzle.initial_state
            self.state = puzzle.initial_state
            self.hidden_statuses = dict(puzzle.hidden_statuses)
            self.hidden_clues = dict(puzzle.hidden_clues)
        elif isinstance(puzzle, PublicState):
            self.initial_state = puzzle
            self.state = puzzle

    def submit_verdict(self, cell: Cell, status: Status) -> VerdictResult:
        """Validates verdict via entailment and performs single atomic reveal (ADR-009)."""
        if cell not in self.state.unsolved:
            return VerdictResult(cell=cell, verdict="ACCEPTED", status=status)

        opposite: Status = "innocent" if status == "criminal" else "criminal"
        status_sat = _is_kb_satisfiable(self.state, ((cell, status),))
        if not status_sat:
            return VerdictResult(cell=cell, verdict="CONTRADICTED")

        opposite_sat = _is_kb_satisfiable(self.state, ((cell, opposite),))
        if opposite_sat:
            return VerdictResult(cell=cell, verdict="NOT_PROVABLE")

        # Acceptance: atomically record proved status and reveal card (single reveal path)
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
    """Fallback deductive agent computing hints & steps strictly from PublicState (§4.4, B4)."""

    def __init__(self, engine: DemoEngine, step_delay_s: float = 0.3) -> None:
        self.engine = engine
        self.step_delay_s = max(0.0, float(step_delay_s))

    def hint(self, state: PublicState) -> tuple[Cell, Status] | None:
        """Returns the first row-major forced move derived strictly from ``PublicState``."""
        unsolved_set = set(state.unsolved)
        for cell in row_major_order(state.n):
            if cell not in unsolved_set:
                continue
            can_crim = _is_kb_satisfiable(state, ((cell, "criminal"),))
            can_inno = _is_kb_satisfiable(state, ((cell, "innocent"),))
            if can_crim and not can_inno:
                return (cell, "criminal")
            if can_inno and not can_crim:
                return (cell, "innocent")
        return None

    def step(self, state: PublicState) -> tuple[DeductionStep, PublicState] | None:
        """Executes one forced deduction step (ADR-009)."""
        next_hint = self.hint(state)
        if next_hint is None:
            return None

        cell, status = next_hint
        result = self.engine.submit_verdict(cell, status)
        if result.verdict != "ACCEPTED":
            return None

        new_state = self.engine.public_state()
        revealed_clue = next((rc.clue for rc in new_state.revealed if rc.cell == cell), None)
        total_vars = new_state.n * new_state.n
        step = DeductionStep(
            step=len(new_state.proved),
            active_clue_ids=tuple(rc.clue.id for rc in new_state.revealed),
            sat_queries=(),
            verdict=(cell, status),
            newly_revealed_clue=revealed_clue,
            kb_counts=KbCounts(
                primary_vars=total_vars,
                aux_vars=0,
                clause_count=len(new_state.revealed) * 2,
            ),
        )
        return step, new_state

    def solve(self, state: PublicState, on_step: Any = None) -> None:
        """Runs the deduction loop emitting per-step callbacks (ADR-009)."""
        current_state = state
        while len(current_state.unsolved) > 0:
            step_result = self.step(current_state)
            if step_result is None:
                break
            step, current_state = step_result
            if on_step is not None:
                on_step(step, current_state)
            if self.step_delay_s > 0.0:
                pygame.time.wait(int(self.step_delay_s * 1000))


def discover_puzzle_files(puzzles_dir: Path | None = None) -> list[Path]:
    """Finds file-based puzzle definitions under ``Source/griductive/core/puzzles/campaign/``."""
    target_dir = puzzles_dir if puzzles_dir is not None else CAMPAIGN_PUZZLES_DIR
    if not target_dir.is_dir():
        return []
    supported = {".json"}
    return sorted(
        path
        for path in target_dir.iterdir()
        if path.is_file() and path.suffix.lower() in supported
    )


def _try_build_production_runtime(
    puzzle_files: list[Path],
) -> tuple[Any, Any, list[PuzzleOption]] | None:
    """Attempts to wire official Role A ``GameEngine`` and Role E ``LogicAgent`` if merged."""
    try:
        engine_mod = importlib.import_module("griductive.core.engine")
        agent_mod = importlib.import_module("griductive.logic.agent")
    except ImportError:
        return None

    engine_cls = getattr(engine_mod, "GameEngine", None)
    agent_cls = getattr(agent_mod, "LogicAgent", None)
    if engine_cls is None or agent_cls is None or not puzzle_files:
        return None

    try:
        loader_mod = importlib.import_module("griductive.core.loader")
        load_fn = getattr(loader_mod, "load_puzzle", None)
    except ImportError:
        load_fn = None

    options: list[PuzzleOption] = []
    for path in puzzle_files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        board_size = int(raw.get("n", 3))
        puzzle_id = str(raw.get("id") or path.stem)
        title = str(raw.get("name") or path.stem.replace("_", " ").upper())
        source: Any = load_fn(path) if callable(load_fn) else path
        options.append(
            PuzzleOption(
                puzzle_id=puzzle_id,
                title=title,
                size=board_size,
                source=source,
                subtitle=f"ARCHIVE // {board_size * board_size} CELLS",
            )
        )

    try:
        engine = engine_cls(options[0].source)
        agent = agent_cls(engine)
    except Exception:
        return None
    return engine, agent, options


def build_runtime(
    step_delay_s: float = 0.3,
    puzzles_dir: Path | None = None,
) -> tuple[PublicState, Any, Any, list[PuzzleOption]]:
    """Builds the active runtime from puzzle files in ``Source/griductive/core/puzzles/``."""
    puzzle_files = discover_puzzle_files(puzzles_dir)
    if not puzzle_files:
        raise FileNotFoundError(
            f"No puzzle JSON files found in {puzzles_dir or CAMPAIGN_PUZZLES_DIR}."
        )

    production = _try_build_production_runtime(puzzle_files)
    if production is not None:
        engine, agent, options = production
        return engine.public_state(), engine, agent, options

    loaded = [load_puzzle_file(path) for path in puzzle_files]
    options = [
        PuzzleOption(
            puzzle_id=p.puzzle_id,
            title=p.title,
            size=p.n,
            source=p,
            subtitle=p.subtitle,
        )
        for p in loaded
    ]
    engine = DemoEngine.from_loaded_puzzle(loaded[0])
    agent = DemoAgent(engine, step_delay_s=step_delay_s)
    return engine.public_state(), engine, agent, options


def main() -> int:
    """Entry point for the Griductive solver."""
    initial_state, engine, agent, options = build_runtime()
    app = GriductiveApp(
        state=initial_state,
        engine=engine,
        agent=agent,
        puzzles=options,
        active_puzzle_id=options[0].puzzle_id if options else None,
        show_start_menu=True,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
