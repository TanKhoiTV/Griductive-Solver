"""Loader tests: one per checked rule of issue #3, plus ADR-003's region resolution.

Every rejection case is built in memory (``parse_payload`` -> ``validate_puzzle``), which is what
issue #3's proposal (b) buys: a broken puzzle is six lines of dict, not a committed file. The two
cases that must name a file go through ``load_puzzle`` and ``tmp_path``.
"""

from __future__ import annotations

import copy
import json

import pytest

from griductive.core.loader import (
    EXTENSIONS,
    ExtensionRegistration,
    PuzzleError,
    load_puzzle,
    parse_payload,
    validate_puzzle,
)

BASE_CELLS: list[dict[str, object]] = [
    {
        "id": "A1",
        "name": "Alice",
        "profession": "Doctor",
        "status": "innocent",
        "clue": {"type": "same", "a": "A1", "b": "B1"},
    },
    {
        "id": "B1",
        "name": "Bob",
        "profession": "Judge",
        "status": "criminal",
        "clue": {"type": "fact", "cell": "A2", "status": "criminal"},
    },
    {
        "id": "A2",
        "name": "Cara",
        "profession": "Baker",
        "status": "innocent",
        "clue": {"type": "exactly", "k": 1, "region": {"type": "row", "index": 2}},
    },
    {
        "id": "B2",
        "name": "Dan",
        "profession": "Guard",
        "status": "innocent",
        "clue": {"type": "at_most", "k": 1, "region": {"type": "column", "letter": "B"}},
    },
]


def payload(**overrides: object) -> dict[str, object]:
    """A valid 2x2 puzzle; ``overrides`` replace a top-level key, ``cells`` included."""
    data: dict[str, object] = {
        "id": "tiny",
        "name": "Tiny Board",
        "n": 2,
        "face_up": ["A1"],
        "cells": copy.deepcopy(BASE_CELLS),
    }
    data.update(overrides)
    return data


def cells(**overrides: object) -> list[dict[str, object]]:
    """The valid cell list, with one cell's keys replaced by ``overrides``."""
    built = copy.deepcopy(BASE_CELLS)
    for cell_id, patch in overrides.items():
        for cell in built:
            if cell["id"] == cell_id:
                cell.update(patch)  # type: ignore[arg-type]
    return built


def load(**overrides: object):
    """Parse and validate, the way ``load_puzzle`` does once the JSON is decoded."""
    return validate_puzzle(parse_payload(payload(**overrides)))


# -- the happy path --------------------------------------------------------------------------


def test_a_valid_puzzle_loads_with_its_board_in_row_major_order() -> None:
    puzzle = load()

    assert puzzle.id == "tiny"
    assert puzzle.name == "Tiny Board"
    assert puzzle.n == 2
    assert puzzle.cell_ids == ("A1", "B1", "A2", "B2")
    assert puzzle.face_up == ("A1",)
    assert [info.name for info in puzzle.cells] == ["Alice", "Bob", "Cara", "Dan"]


def test_the_hidden_side_is_private_and_read_only() -> None:
    puzzle = load()

    # Not on the public surface: the contract scan looks for these names on anything a
    # non-engine layer can reach (Boundary 1, issue #2).
    assert not hasattr(puzzle, "statuses")
    assert not hasattr(puzzle, "clues")
    assert dict(puzzle._hidden_statuses) == {
        "A1": "innocent",
        "B1": "criminal",
        "A2": "innocent",
        "B2": "innocent",
    }
    with pytest.raises(TypeError):
        puzzle._hidden_statuses["A1"] = "criminal"  # type: ignore[index]


def test_a_region_resolves_to_cells_in_row_major_order() -> None:
    puzzle = load()

    # Row 2, spelled {"type": "row", "index": 2}, resolves to its members, not to "row 2".
    assert puzzle._hidden_clues["A2"].region_cells == ("A2", "B2")
    # Column B is a column of the grid, top to bottom.
    assert puzzle._hidden_clues["B2"].region_cells == ("B1", "B2")
    # SAME carries two cells, ordered by the board rather than by the file.
    assert puzzle._hidden_clues["A1"].region_cells == ("A1", "B1")


def test_an_explicit_cell_region_is_normalised_to_row_major_order() -> None:
    puzzle = load(
        cells=cells(B2={"clue": {"type": "at_least", "k": 1, "region": {
            "type": "cells", "cells": ["B2", "A1"]}}}),
    )

    assert puzzle._hidden_clues["B2"].region_cells == ("A1", "B2")


def test_a_neighbors_region_excludes_the_cell_itself() -> None:
    grid = [
        {
            "id": f"{column}{row}",
            "name": f"{column}{row} name",
            "profession": "Guard",
            "status": "innocent",
            "clue": {"type": "at_least", "k": 0, "region": {"type": "neighbors", "cell": "B2"}},
        }
        for row in range(1, 4)
        for column in "ABC"
    ]
    puzzle = load(n=3, face_up=["A1"], cells=grid)

    # §2.1: an interior cell has eight neighbours and is not one of them.
    around = puzzle._hidden_clues["B2"].region_cells
    assert len(around) == 8
    assert "B2" not in around
    assert around == ("A1", "B1", "C1", "A2", "C2", "A3", "B3", "C3")


def test_a_corner_neighbors_region_has_three_cells() -> None:
    grid = [
        {
            "id": f"{column}{row}",
            "name": f"{column}{row} name",
            "profession": "Guard",
            "status": "innocent",
            "clue": {"type": "at_most", "k": 1, "region": {"type": "neighbors", "cell": "A1"}},
        }
        for row in range(1, 4)
        for column in "ABC"
    ]
    puzzle = load(n=3, face_up=["A1"], cells=grid)

    assert puzzle._hidden_clues["A1"].region_cells == ("B1", "A2", "B2")


# -- R1: the cell count equals n * n ---------------------------------------------------------


def test_r1_a_cell_count_that_disagrees_with_n_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(n=3)

    assert caught.value.key == "cells"
    assert "expected 9 cells for n=3, found 4" in caught.value.message


def test_r1_a_grid_whose_width_has_no_column_letter_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(n=0)

    assert caught.value.key == "n"


# -- R2: no duplicate cell id ----------------------------------------------------------------


def test_r2_a_duplicate_cell_id_is_rejected() -> None:
    duplicated = cells()
    duplicated[1]["id"] = "A1"

    with pytest.raises(PuzzleError) as caught:
        load(cells=duplicated)

    assert caught.value.key == "cells[1].id"
    assert "duplicate cell id" in caught.value.message


# -- R3: every referenced cell exists --------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "key"),
    [
        ({"face_up": ["A1", "D4"]}, "face_up[1]"),
        ({"cells": cells(B1={"clue": {"type": "fact", "cell": "D4", "status": "criminal"}})},
         "cells[1].clue.cell"),
        ({"cells": cells(B1={"clue": {"type": "same", "a": "A1", "b": "D4"}})},
         "cells[1].clue.b"),
        ({"cells": cells(B2={"clue": {"type": "at_most", "k": 0, "region": {
            "type": "cells", "cells": ["Z9"]}}})}, "cells[3].clue.region.cells[0]"),
    ],
    ids=["face_up", "fact", "same", "region cells"],
)
def test_r3_a_reference_to_a_cell_that_does_not_exist_is_rejected(
    override: dict[str, object], key: str
) -> None:
    with pytest.raises(PuzzleError) as caught:
        load(**override)

    assert caught.value.key == key


def test_r3_a_cell_id_outside_the_grid_is_not_a_cell_of_this_puzzle() -> None:
    outside = cells(B2={"id": "C3"})

    with pytest.raises(PuzzleError) as caught:
        load(cells=outside)

    assert caught.value.key == "cells[3].id"
    assert "not a cell of a 2x2 grid" in caught.value.message


# -- R4: 0 <= k <= |R| -----------------------------------------------------------------------


@pytest.mark.parametrize("k", [-1, 3], ids=["below zero", "above the region size"])
def test_r4_a_k_outside_the_region_is_rejected(k: int) -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(A2={"clue": {"type": "exactly", "k": k,
                                      "region": {"type": "row", "index": 2}}}))

    assert caught.value.key == "cells[2].clue.k"
    assert caught.value.message == "expected 0..2, got {}".format(k)


def test_r4_no_is_spelled_as_exactly_zero(ADR_003: bool = True) -> None:
    puzzle = load(cells=cells(A2={"clue": {"type": "exactly", "k": 0,
                                           "region": {"type": "row", "index": 2}}}))

    assert puzzle._hidden_clues["A2"].k == 0


# -- R5: every face_up entry names a real cell -----------------------------------------------


def test_r5_a_face_up_entry_that_names_no_cell_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(face_up=["A1", "A3"])

    assert caught.value.key == "face_up[1]"
    assert "not a cell of this puzzle" in caught.value.message


def test_r5_a_duplicated_face_up_card_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(face_up=["A1", "A1"])

    assert caught.value.key == "face_up[1]"
    assert "duplicate face-up card" in caught.value.message


# -- R6: regions resolve inside the grid -----------------------------------------------------


@pytest.mark.parametrize(
    ("region", "key"),
    [
        ({"type": "row", "index": 3}, "region.index"),
        ({"type": "row", "index": 0}, "region.index"),
        ({"type": "column", "letter": "C"}, "region.letter"),
        ({"type": "column", "letter": "b"}, "region.letter"),
        ({"type": "diagonal"}, "region.type"),
    ],
)
def test_r6_a_region_that_leaves_the_grid_is_rejected(region: dict[str, object], key: str) -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(A2={"clue": {"type": "exactly", "k": 1, "region": region}}))

    assert caught.value.key == f"cells[2].clue.{key}"


# -- R7: no region repeats a cell ------------------------------------------------------------


def test_r7_a_region_may_not_repeat_a_cell() -> None:
    # |R| is what R4 bounds k by, so a repeated cell would make an impossible k look legal.
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(A2={"clue": {"type": "at_most", "k": 1, "region": {
            "type": "cells", "cells": ["A2", "B2", "A2"]}}}))

    assert caught.value.key == "cells[2].clue.region.cells[2]"
    assert caught.value.message == "duplicate cell 'A2' in region"


def test_r7_a_repeated_cell_cannot_widen_the_k_range() -> None:
    # Two cells spelled three times must still not admit k=3, which is the defect R7 prevents.
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(A2={"clue": {"type": "at_most", "k": 3, "region": {
            "type": "cells", "cells": ["A2", "B2", "A2"]}}}))

    assert "duplicate cell" in caught.value.message


# -- ADR-003: display names are unique -------------------------------------------------------


def test_adr_003_a_duplicate_display_name_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"name": "Alice"}))

    assert caught.value.key == "cells[3].name"
    assert "duplicate display name 'Alice'" in caught.value.message
    assert "A1" in caught.value.message


# -- the clue kinds --------------------------------------------------------------------------


def test_a_status_outside_the_two_spellings_is_rejected() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B1={"clue": {"type": "fact", "cell": "A2", "status": "guilty"}}))

    assert caught.value.key == "cells[1].clue.status"


def test_an_unknown_clue_type_is_not_silently_an_extension() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B1={"clue": {"type": "exatly", "k": 1,
                                      "region": {"type": "row", "index": 1}}}))

    assert caught.value.key == "cells[1].clue.type"
    assert "unknown clue type 'exatly'" in caught.value.message
    assert "EXTENSIONS" in caught.value.message


def test_a_registered_extension_carries_its_payload_and_resolved_regions(monkeypatch) -> None:
    seen: list[str] = []
    monkeypatch.setitem(
        EXTENSIONS,
        "count_compare",
        ExtensionRegistration(
            validate=lambda raw, source: seen.append(raw["with"]),
            region_fields=("region",),
        ),
    )

    puzzle = load(cells=cells(B2={"clue": {
        "type": "count_compare",
        "with": "row 1",
        "region": {"type": "row", "index": 2},
    }}))

    assert seen == ["row 1"], "the validator receives the raw clue"
    clue = puzzle._hidden_clues["B2"]
    assert clue.kind == "count_compare"
    assert clue.region_cells == ("A2", "B2"), "an extension region resolves like any other"
    assert dict(clue.payload) == {
        "with": "row 1",
        "region": {"type": "row", "index": 2},
        "region_cells": ("A2", "B2"),
    }


def test_count_compare_resolves_both_regions() -> None:
    puzzle = load(cells=cells(B2={"clue": {
        "type": "count_compare",
        "left": {"type": "row", "index": 1},
        "right": {"type": "column", "letter": "B"},
    }}))

    clue = puzzle._hidden_clues["B2"]
    assert clue.kind == "count_compare"
    assert clue.region_cells == ("A1", "B1", "B2")
    assert clue.payload["left_cells"] == ("A1", "B1")
    assert clue.payload["right_cells"] == ("B1", "B2")


def test_count_compare_requires_both_regions() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "count_compare",
            "left": {"type": "row", "index": 1},
        }}))

    assert caught.value.key == "right"


def test_compound_resolves_guard_and_body() -> None:
    puzzle = load(cells=cells(B2={"clue": {
        "type": "compound",
        "guard": {"type": "cells", "cells": ["A1"]},
        "body": {"type": "row", "index": 1},
        "if_criminal": {"type": "at_least", "k": 1},
        "if_innocent": {"type": "exactly", "k": 0},
    }}))

    clue = puzzle._hidden_clues["B2"]
    assert clue.kind == "compound"
    assert clue.region_cells == ("A1", "B1")
    assert clue.payload["guard_cells"] == ("A1",)
    assert clue.payload["body_cells"] == ("A1", "B1")
    assert clue.payload["if_criminal"] == {"type": "at_least", "k": 1}
    assert clue.payload["if_innocent"] == {"type": "exactly", "k": 0}


def test_compound_region_cells_is_the_union_of_guard_and_body() -> None:
    puzzle = load(cells=cells(B2={"clue": {
        "type": "compound",
        "guard": {"type": "cells", "cells": ["B2"]},
        "body": {"type": "row", "index": 1},
        "if_criminal": {"type": "at_most", "k": 1},
        "if_innocent": {"type": "at_least", "k": 0},
    }}))

    clue = puzzle._hidden_clues["B2"]
    assert clue.region_cells == ("A1", "B1", "B2")
    assert clue.payload["guard_cells"] == ("B2",)
    assert clue.payload["body_cells"] == ("A1", "B1")


def test_compound_requires_both_branches() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": {"type": "at_least", "k": 1},
        }}))

    assert caught.value.key == "if_innocent"


def test_compound_rejects_a_non_counting_branch() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": {"type": "same", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        }}))

    assert caught.value.key == "if_criminal.type"
    assert "at_least" in caught.value.message


def test_compound_rejects_a_multi_cell_guard() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1", "B1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": {"type": "at_least", "k": 1},
            "if_innocent": {"type": "exactly", "k": 0},
        }}))

    assert caught.value.key == "guard"
    assert "exactly one guard cell" in caught.value.message


def test_compound_rejects_a_branch_k_outside_the_body() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": {"type": "at_least", "k": 3},
            "if_innocent": {"type": "exactly", "k": 0},
        }}))

    assert caught.value.key == "if_criminal.k"
    assert "expected 0..2" in caught.value.message


def test_compound_rejects_a_branch_with_its_own_region() -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": {
                "type": "at_least",
                "k": 1,
                "region": {"type": "row", "index": 1},
            },
            "if_innocent": {"type": "exactly", "k": 0},
        }}))

    assert caught.value.key == "if_criminal.region"
    assert "branches carry only type and k" in caught.value.message


@pytest.mark.parametrize(
    ("branch", "key"),
    [
        ({"k": 1}, "if_criminal.type"),
        ({"type": "at_least"}, "if_criminal.k"),
    ],
    ids=["missing type", "missing k"],
)
def test_compound_branch_requires_type_and_k(branch, key) -> None:
    with pytest.raises(PuzzleError) as caught:
        load(cells=cells(B2={"clue": {
            "type": "compound",
            "guard": {"type": "cells", "cells": ["A1"]},
            "body": {"type": "row", "index": 1},
            "if_criminal": branch,
            "if_innocent": {"type": "exactly", "k": 0},
        }}))

    assert caught.value.key == key


# -- shape defects are caught at parse time --------------------------------------------------


@pytest.mark.parametrize(
    ("override", "key"),
    [
        ({"id": 7}, "id"),
        ({"cells": {}}, "cells"),
        ({"face_up": "A1"}, "face_up"),
        ({"n": "2"}, "n"),
    ],
    ids=["id is not a string", "cells is not a list", "face_up is not a list", "n is a string"],
)
def test_a_payload_with_the_wrong_shape_is_rejected_at_parse(
    override: dict[str, object], key: str
) -> None:
    with pytest.raises(PuzzleError) as caught:
        parse_payload(payload(**override), source="broken.json")

    assert caught.value.key == key
    assert caught.value.source == "broken.json"


def test_a_cell_missing_a_schema_key_is_rejected_and_names_it() -> None:
    incomplete = cells()
    del incomplete[2]["profession"]

    with pytest.raises(PuzzleError) as caught:
        parse_payload(payload(cells=incomplete))

    assert caught.value.key == "cells[2].profession"


# -- loading from disk -----------------------------------------------------------------------


def test_load_puzzle_names_the_file_and_the_key(tmp_path) -> None:
    path = tmp_path / "broken.json"
    data = payload(cells=cells(A2={"clue": {"type": "exactly", "k": 9,
                                           "region": {"type": "row", "index": 2}}}))
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(PuzzleError) as caught:
        load_puzzle(path)

    assert caught.value.source == str(path)
    assert caught.value.key == "cells[2].clue.k"
    assert str(path) in str(caught.value)


def test_load_puzzle_reads_a_valid_file(tmp_path) -> None:
    path = tmp_path / "tiny.json"
    path.write_text(json.dumps(payload()), encoding="utf-8")

    puzzle = load_puzzle(path)

    assert puzzle.cell_ids == ("A1", "B1", "A2", "B2")


def test_load_puzzle_rejects_invalid_json_and_names_the_file(tmp_path) -> None:
    path = tmp_path / "torn.json"
    path.write_text('{"id": "tiny",', encoding="utf-8")

    with pytest.raises(PuzzleError) as caught:
        load_puzzle(path)

    assert caught.value.source == str(path)
    assert "invalid JSON" in caught.value.message


def test_load_puzzle_rejects_a_missing_file(tmp_path) -> None:
    missing = tmp_path / "absent.json"

    with pytest.raises(PuzzleError) as caught:
        load_puzzle(missing)

    assert "cannot read puzzle file" in caught.value.message
