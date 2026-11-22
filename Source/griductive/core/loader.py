"""The puzzle loader: Boundary 6, the input to both the engine and the encoder.

Every other layer is allowed to assume whatever this module guarantees, so it is deliberately
strict. It fails hard, naming the file and the JSON key that broke a rule, because a puzzle with
a silent defect would show up later as a wrong result about DPLL (Boundary 5) or an unexplained
`UNSOLVABLE` in the report.

The format is frozen in ADR-003; the rules are issue #3's six, plus the one ADR-003 adds:

===== =============================================================================
R1    the cell count equals ``n * n``
R2    no duplicate cell id
R3    every referenced cell exists (``face_up``, clue cells, region members)
R4    every ``k`` is an integer with ``0 <= k <= |R|`` (§3.2)
R5    every ``face_up`` entry names a real cell
R6    regions resolve inside the grid, and a ``neighbors`` region excludes its own cell (§2.1)
R7    no region repeats a cell, or ``|R|`` is not the size of anything
ADR   display names are unique, or ``primary_order`` is not a total order (ADR-003)
===== =============================================================================

Two more things this module does that no consumer should repeat:

* **It resolves a region to its member cells, in row-major order** (ADR-003). Downstream never
  re-implements the region grammar: the encoder receives cells, and the GUI receives cells to
  highlight. ``Clue.region_cells`` is that resolution, so Boundary 4 gets it for free.
* **It keeps the hidden side private.** ``validate_puzzle`` returns a ``Puzzle`` whose true
  statuses and unrevealed clues sit behind ``_hidden_statuses`` and ``_hidden_clues``. The
  public return of a loader is a board, not a solution (Boundary 1, issue #2's scan).

The parse/validate split is issue #3's proposal (b): ``parse_payload`` is thin and type-minded,
``validate_puzzle`` owns the rules, so a test can build an invalid puzzle in memory instead of
committing a broken file for every rejection case.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from .contracts import Cell, CellInfo, Clue, Status, row_major_order
from .puzzle import Puzzle, PuzzleDraft

#: Column letters, in the order §2.1 letters the grid.
COLUMNS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

#: The six core templates of §3.2. Anything else is an extension (ADR-004).
CORE_KINDS = frozenset({"fact", "same", "different", "exactly", "at_least", "at_most"})

#: The counting kinds, which carry a ``k`` and a region.
COUNTING_KINDS = frozenset({"exactly", "at_least", "at_most"})

#: The two-way kinds, which carry two cells.
PAIR_KINDS = frozenset({"same", "different"})

#: Registered extensions, by clue kind. A registration validates an extension's non-region fields
#: and declares which fields are regions (ADR-010). An unregistered kind is a typo, not an
#: extension, so it is rejected instead of riding through untouched.
@dataclass(frozen=True)
class ExtensionRegistration:
    #: Validate the fields an extension carries beyond its regions.
    validate: Callable[[Mapping[str, object], str], None]
    #: Names of payload fields that hold ADR-003 region spellings.
    region_fields: tuple[str, ...] = ()
    #: Validate invariants that need the resolved regions, after the loader resolves them.
    validate_resolved: (
        Callable[[Mapping[str, object], Mapping[str, tuple[Cell, ...]], str], None] | None
    ) = None


EXTENSIONS: dict[str, ExtensionRegistration] = {}

#: The two statuses, spelled as the puzzle file spells them (§2.1).
STATUSES: tuple[Status, ...] = ("criminal", "innocent")


class PuzzleError(ValueError):
    """A puzzle that broke a checked rule, named by file and key.

    ``PuzzleError`` subclasses ``ValueError`` on purpose: a caller that only wants "this file is
    wrong" does not have to know this type, and a caller that wants the key can have it.
    """

    def __init__(self, source: str, key: str, message: str) -> None:
        self.source = source
        self.key = key
        self.message = message
        super().__init__(f"{source}: {key}: {message}" if key else f"{source}: {message}")


def load_puzzle(path: str | Path) -> Puzzle:
    """Read, parse and validate one puzzle file.

    The path is the error's ``source`` for every rule, so a failing CI run names the file.
    """
    source = str(path)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PuzzleError(source, "", f"cannot read puzzle file ({exc})") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PuzzleError(source, "", f"invalid JSON ({exc.msg} at line {exc.lineno})") from exc
    return validate_puzzle(parse_payload(payload, source=source))


def parse_payload(payload: object, *, source: str = "<memory>") -> PuzzleDraft:
    """Turn decoded JSON into a draft, checking types and nothing else.

    No rule from the table above runs here. The only job is "the JSON has the keys the schema
    names, and each holds the kind of value the schema names", so ``validate_puzzle`` can then
    talk about cells and regions rather than about ``object``.
    """
    data = _as_mapping(payload, "", source)
    cells_raw = _as_list(_require(data, "cells", "", source), "cells", source)
    face_up_raw = _as_list(_require(data, "face_up", "", source), "face_up", source)

    cells: list[Mapping[str, object]] = []
    for position, cell_raw in enumerate(cells_raw):
        where = f"cells[{position}]"
        cell = _as_mapping(cell_raw, where, source)
        for key in ("id", "name", "profession", "status"):
            _as_str(_require(cell, key, where, source), f"{where}.{key}", source)
        _as_mapping(_require(cell, "clue", where, source), f"{where}.clue", source)
        cells.append(cell)

    return PuzzleDraft(
        id=_as_str(_require(data, "id", "", source), "id", source),
        name=_as_str(_require(data, "name", "", source), "name", source),
        n=_as_int(_require(data, "n", "", source), "n", source),
        cells=tuple(cells),
        face_up=tuple(face_up_raw),
        source=source,
    )


def validate_puzzle(draft: PuzzleDraft, *, source: str | None = None) -> Puzzle:
    """Check every rule above and return the finished ``Puzzle``.

    ``source`` defaults to the draft's own, so the common path names the file without repeating
    the argument. Rules run in the order a reader repairs them: grid, then cells, then the cards
    that start face up, then the clues.
    """
    where_source = source or draft.source

    # R1's other half: a grid whose width has no letter, or no width at all, is not a grid.
    if not isinstance(draft.n, int) or isinstance(draft.n, bool):
        raise PuzzleError(where_source, "n", f"expected an integer, got {type(draft.n).__name__}")
    n = draft.n
    if not 1 <= n <= len(COLUMNS):
        raise PuzzleError(where_source, "n", f"expected 1..{len(COLUMNS)}, got {n}")

    order = row_major_order(n)
    position = {cell: index for index, cell in enumerate(order)}

    # R1: the cell count equals n * n.
    if len(draft.cells) != n * n:
        raise PuzzleError(
            where_source,
            "cells",
            f"expected {n * n} cells for n={n}, found {len(draft.cells)}",
        )

    infos: list[CellInfo] = []
    statuses: dict[Cell, Status] = {}
    clues: dict[Cell, Clue] = {}
    seen_names: dict[str, Cell] = {}

    for index, raw in enumerate(draft.cells):
        where = f"cells[{index}]"

        # R3, first half: the id must be a cell of this grid, which also rejects a malformed id
        # such as "c4" or "AA1" without a separate spelling rule.
        cell = _as_str(raw["id"], f"{where}.id", where_source)
        if cell not in position:
            raise PuzzleError(
                where_source, f"{where}.id", f"{cell!r} is not a cell of a {n}x{n} grid"
            )
        # R2: no duplicate cell id.
        if cell in statuses:
            raise PuzzleError(where_source, f"{where}.id", f"duplicate cell id {cell!r}")

        name = _as_str(raw["name"], f"{where}.name", where_source)
        # ADR-003: display names are unique, or primary_order is not a total order.
        if name in seen_names:
            raise PuzzleError(
                where_source,
                f"{where}.name",
                f"duplicate display name {name!r}, also used by {seen_names[name]}",
            )
        seen_names[name] = cell

        profession = _as_str(raw["profession"], f"{where}.profession", where_source)
        status = _as_str(raw["status"], f"{where}.status", where_source)
        if status not in STATUSES:
            raise PuzzleError(
                where_source, f"{where}.status", f"expected one of {STATUSES}, got {status!r}"
            )

        infos.append(CellInfo(id=cell, name=name, profession=profession))
        statuses[cell] = status  # type: ignore[assignment]  # checked against STATUSES above
        clues[cell] = _build_clue(
            cell,
            _as_mapping(raw["clue"], f"{where}.clue", where_source),
            n=n,
            position=position,
            where=f"{where}.clue",
            source=where_source,
        )

    face_up = _resolve_face_up(draft.face_up, position, source=where_source)

    # Row-major, so a reader who iterates cells walks the board the way §2.2 numbers it.
    infos.sort(key=lambda info: position[info.id])

    return Puzzle(
        id=draft.id,
        name=draft.name,
        n=n,
        cells=tuple(infos),
        face_up=face_up,
        _hidden_statuses=MappingProxyType(statuses),
        _hidden_clues=MappingProxyType(clues),
    )


def _resolve_face_up(
    face_up: tuple[object, ...], position: Mapping[Cell, int], *, source: str
) -> tuple[Cell, ...]:
    """R5 and R3 for the cards that start revealed, returned in row-major order."""
    resolved: list[Cell] = []
    for index, entry in enumerate(face_up):
        key = f"face_up[{index}]"
        if not isinstance(entry, str):
            raise PuzzleError(source, key, f"expected a cell id, got {type(entry).__name__}")
        # R5 / R3: the entry names a cell of this grid.
        if entry not in position:
            raise PuzzleError(source, key, f"{entry!r} is not a cell of this puzzle")
        if entry in resolved:
            raise PuzzleError(source, key, f"duplicate face-up card {entry!r}")
        resolved.append(entry)
    return tuple(sorted(resolved, key=position.__getitem__))


def _build_clue(
    cell: Cell,
    raw: Mapping[str, object],
    *,
    n: int,
    position: Mapping[Cell, int],
    where: str,
    source: str,
) -> Clue:
    """Resolve one clue into a ``Clue`` whose ``region_cells`` are real cells, in row-major order.

    ``id`` is the owning cell's id, because a cell hides exactly one clue (contracts.Clue). The
    six core kinds are validated field by field; an extension is handed to its registered
    validator and its payload rides through untouched (ADR-003, ADR-004).
    """
    kind = _as_str(_require(raw, "type", where, source), f"{where}.type", source)

    if kind == "fact":
        target = _cell_ref(raw, "cell", position, where=where, source=source)
        status = _as_str(_require(raw, "status", where, source), f"{where}.status", source)
        if status not in STATUSES:
            raise PuzzleError(
                source, f"{where}.status", f"expected one of {STATUSES}, got {status!r}"
            )
        return Clue(
            id=cell,
            kind=kind,
            region_cells=(target,),
            status=status,  # type: ignore[arg-type]  # checked against STATUSES above
        )

    if kind in PAIR_KINDS:
        first = _cell_ref(raw, "a", position, where=where, source=source)
        second = _cell_ref(raw, "b", position, where=where, source=source)
        return Clue(
            id=cell,
            kind=kind,
            region_cells=_row_major((first, second), position),
        )

    if kind in COUNTING_KINDS:
        region = _resolve_region(
            _require(raw, "region", where, source), n=n, position=position,
            where=f"{where}.region", source=source,
        )
        k = _as_int(_require(raw, "k", where, source), f"{where}.k", source)
        # R4: 0 <= k <= |R| (§3.2). NO is spelled as {"type": "exactly", "k": 0} (ADR-003).
        if not 0 <= k <= len(region):
            raise PuzzleError(source, f"{where}.k", f"expected 0..{len(region)}, got {k}")
        return Clue(id=cell, kind=kind, region_cells=region, k=k)

    registration = EXTENSIONS.get(kind)
    if registration is None:
        raise PuzzleError(
            source,
            f"{where}.type",
            f"unknown clue type {kind!r}; the six core kinds are {sorted(CORE_KINDS)} and an "
            "extension must be registered in core.loader.EXTENSIONS (ADR-004, ADR-010)",
        )
    registration.validate(raw, source)
    payload = {key: value for key, value in raw.items() if key != "type"}
    resolved_regions: list[tuple[Cell, ...]] = []
    resolved_by_field: dict[str, tuple[Cell, ...]] = {}
    region_cells: tuple[Cell, ...] = ()
    for field in registration.region_fields:
        if field not in raw:
            raise PuzzleError(
                source, f"{where}.{field}", f"missing region field {field!r}"
            )
        resolved = _resolve_region(
            raw[field], n=n, position=position, where=f"{where}.{field}", source=source
        )
        payload[f"{field}_cells"] = resolved
        resolved_regions.append(resolved)
        resolved_by_field[field] = resolved
    if registration.validate_resolved is not None:
        registration.validate_resolved(raw, resolved_by_field, source)
    if resolved_regions:
        region_cells = tuple(
            sorted(
                {cell for region in resolved_regions for cell in region},
                key=position.__getitem__,
            )
        )
    elif "region" in raw:
        # Backwards-compatible spelling for one-region extensions that predate ADR-010.
        region_cells = _resolve_region(
            raw["region"], n=n, position=position, where=f"{where}.region", source=source
        )
    return Clue(id=cell, kind=kind, region_cells=region_cells, payload=payload)


def _resolve_region(
    region: object,
    *,
    n: int,
    position: Mapping[Cell, int],
    where: str,
    source: str,
) -> tuple[Cell, ...]:
    """Resolve one of ADR-003's four region spellings to its cells, in row-major order.

    A ``neighbors`` region excludes the cell itself (§2.1), so an interior cell has eight and a
    corner has three. That exclusion is R6, and it is checked here rather than downstream because
    no consumer re-implements this grammar.
    """
    data = _as_mapping(region, where, source)
    kind = _as_str(_require(data, "type", where, source), f"{where}.type", source)

    if kind == "row":
        index = _as_int(_require(data, "index", where, source), f"{where}.index", source)
        if not 1 <= index <= n:
            raise PuzzleError(source, f"{where}.index", f"expected 1..{n}, got {index}")
        return tuple(f"{column}{index}" for column in COLUMNS[:n])

    if kind == "column":
        letter = _as_str(_require(data, "letter", where, source), f"{where}.letter", source)
        if letter not in COLUMNS[:n]:
            raise PuzzleError(
                source,
                f"{where}.letter",
                f"expected one of {list(COLUMNS[:n])}, got {letter!r}",
            )
        return tuple(f"{letter}{row}" for row in range(1, n + 1))

    if kind == "neighbors":
        cell = _cell_ref(data, "cell", position, where=where, source=source)
        return _neighbors(cell, n=n, position=position)

    if kind == "cells":
        entries = _as_list(_require(data, "cells", where, source), f"{where}.cells", source)
        resolved: list[Cell] = []
        for index, entry in enumerate(entries):
            key = f"{where}.cells[{index}]"
            cell = _cell_value(entry, position, key=key, source=source)
            # A repeated cell is not a longer region: it would inflate |R|, which is what R4
            # bounds k by, and the encoder would receive one literal twice. Same rule as
            # face_up, for the same reason.
            if cell in resolved:
                raise PuzzleError(source, key, f"duplicate cell {cell!r} in region")
            resolved.append(cell)
        if not resolved:
            raise PuzzleError(source, f"{where}.cells", "expected at least one cell")
        return _row_major(resolved, position)

    raise PuzzleError(
        source,
        f"{where}.type",
        f"unknown region type {kind!r}; expected row, column, neighbors or cells (ADR-003)",
    )


def _neighbors(cell: Cell, *, n: int, position: Mapping[Cell, int]) -> tuple[Cell, ...]:
    """The eight cells around ``cell``, or three in a corner, never ``cell`` itself (§2.1)."""
    column = COLUMNS.index(cell[0])
    row = int(cell[1:])
    around = [
        f"{COLUMNS[c]}{r}"
        for r in range(row - 1, row + 2)
        for c in range(column - 1, column + 2)
        if (c, r) != (column, row) and 0 <= c < n and 1 <= r <= n
    ]
    return _row_major(around, position)


def _row_major(
    cells: list[Cell] | tuple[Cell, ...], position: Mapping[Cell, int]
) -> tuple[Cell, ...]:
    """Sort cells into row-major order, so ``region_cells`` is one deterministic tuple."""
    return tuple(sorted(cells, key=position.__getitem__))


def _cell_ref(
    raw: Mapping[str, object], key: str, position: Mapping[Cell, int], *, where: str, source: str
) -> Cell:
    """Read one cell reference and reject it unless it names a cell of this grid (R3)."""
    return _cell_value(
        _require(raw, key, where, source), position, key=f"{where}.{key}", source=source
    )


def _cell_value(value: object, position: Mapping[Cell, int], *, key: str, source: str) -> Cell:
    """Check one bare cell id against the grid (R3)."""
    cell = _as_str(value, key, source)
    if cell not in position:
        raise PuzzleError(source, key, f"{cell!r} is not a cell of this puzzle")
    return cell


def _validate_count_compare(raw: Mapping[str, object], source: str) -> None:
    """Validate the non-region fields of the count-comparison extension (ADR-004, ADR-010)."""
    for field in ("left", "right"):
        if field not in raw:
            raise PuzzleError(source, field, "missing key")
        if not isinstance(raw[field], Mapping):
            raise PuzzleError(
                source, field, f"expected a region mapping, got {type(raw[field]).__name__}"
            )


EXTENSIONS["count_compare"] = ExtensionRegistration(
    validate=_validate_count_compare,
    region_fields=("left", "right"),
)


COMPOUND_BRANCHES = ("if_criminal", "if_innocent")
COMPOUND_BRANCH_KEYS = frozenset({"type", "k"})


def _validate_compound(raw: Mapping[str, object], source: str) -> None:
    """Validate the shape of a compound clue before its regions are resolved (ADR-004)."""
    for field in ("guard", "body"):
        if field not in raw:
            raise PuzzleError(source, field, "missing key")
        if not isinstance(raw[field], Mapping):
            raise PuzzleError(
                source, field, f"expected a region mapping, got {type(raw[field]).__name__}"
            )

    for field in COMPOUND_BRANCHES:
        if field not in raw:
            raise PuzzleError(source, field, "missing key")
        branch = raw[field]
        if not isinstance(branch, Mapping):
            raise PuzzleError(
                source, field, f"expected a branch mapping, got {type(branch).__name__}"
            )
        unexpected = set(branch) - COMPOUND_BRANCH_KEYS
        if unexpected:
            key = sorted(unexpected)[0]
            raise PuzzleError(
                source,
                f"{field}.{key}",
                "unexpected key in a compound branch; branches carry only type and k",
            )
        branch_type = branch.get("type")
        if not isinstance(branch_type, str) or branch_type not in COUNTING_KINDS:
            raise PuzzleError(
                source,
                f"{field}.type",
                f"expected one of {sorted(COUNTING_KINDS)}, got {branch_type!r}",
            )
        branch_k = branch.get("k")
        if not isinstance(branch_k, int) or isinstance(branch_k, bool):
            raise PuzzleError(
                source,
                f"{field}.k",
                f"expected an integer, got {type(branch_k).__name__}",
            )


def _validate_compound_resolved(
    raw: Mapping[str, object],
    regions: Mapping[str, tuple[Cell, ...]],
    source: str,
) -> None:
    """Check the invariants that need the resolved guard and body regions."""
    guard_cells = regions["guard"]
    if len(guard_cells) != 1:
        raise PuzzleError(
            source, "guard", f"expected exactly one guard cell, got {len(guard_cells)}"
        )

    body_cells = regions["body"]
    for field in COMPOUND_BRANCHES:
        branch = raw[field]
        assert isinstance(branch, Mapping)
        branch_k = branch["k"]
        assert isinstance(branch_k, int)
        if not 0 <= branch_k <= len(body_cells):
            raise PuzzleError(
                source,
                f"{field}.k",
                f"expected 0..{len(body_cells)}, got {branch_k}",
            )


EXTENSIONS["compound"] = ExtensionRegistration(
    validate=_validate_compound,
    region_fields=("guard", "body"),
    validate_resolved=_validate_compound_resolved,
)


def _require(mapping: Mapping[str, object], key: str, where: str, source: str) -> object:
    if key not in mapping:
        raise PuzzleError(source, f"{where}.{key}" if where else key, "missing key")
    return mapping[key]


def _as_mapping(value: object, where: str, source: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise PuzzleError(
            source, where, f"expected an object, got {type(value).__name__}"
        )
    return value


def _as_list(value: object, where: str, source: str) -> list[object]:
    if not isinstance(value, list):
        raise PuzzleError(source, where, f"expected a list, got {type(value).__name__}")
    return value


def _as_str(value: object, where: str, source: str) -> str:
    if not isinstance(value, str):
        raise PuzzleError(source, where, f"expected a string, got {type(value).__name__}")
    return value


def _as_int(value: object, where: str, source: str) -> int:
    # bool is an int in Python, and ``"k": true`` is a typo, not a count.
    if not isinstance(value, int) or isinstance(value, bool):
        raise PuzzleError(source, where, f"expected an integer, got {type(value).__name__}")
    return value
