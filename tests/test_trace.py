"""The report and GUI consume the same detached, JSON-ready step schema."""

import json
from types import MappingProxyType

import pytest

from griductive.core.contracts import Clue, DeductionStep, EncodedKB, KbCounts, SatQuery
from griductive.core.engine import GameEngine
from griductive.core.loader import parse_payload, validate_puzzle
from griductive.logic.agent import LogicAgent
from griductive.logic.binary import encode_binary_clue
from griductive.logic.dpll import solve
from griductive.logic.trace import step_to_dict, trace_to_dicts
from griductive.logic.varmap import build_var_map


def test_step_serialization_preserves_queries_reveal_and_pre_verdict_counts():
    clue = Clue("B1", "exactly", ("A2", "B2"), k=1)
    step = DeductionStep(
        1, ("A1",),
        (SatQuery("B1", "innocent", "UNSAT"), SatQuery("B1", "criminal", "SAT")),
        ("B1", "criminal"), clue, KbCounts(4, 2, 7),
    )
    exported = step_to_dict(step)
    assert exported == {
        "step": 1,
        "active_clue_ids": ["A1"],
        "sat_queries": [
            {"cell": "B1", "assumed": "innocent", "result": "UNSAT"},
            {"cell": "B1", "assumed": "criminal", "result": "SAT"},
        ],
        "verdict": {"cell": "B1", "status": "criminal"},
        "newly_revealed_clue": {
            "id": "B1", "kind": "exactly", "region_cells": ["A2", "B2"],
            "status": None, "k": 1, "payload": {},
        },
        "kb_counts": {"primary_vars": 4, "aux_vars": 2, "clause_count": 7},
    }
    assert json.loads(json.dumps(exported)) == exported


def test_export_copies_nested_extension_payloads_without_altering_the_record():
    payload = MappingProxyType({"items": ({"cells": ["A1", "B1"]},)})
    clue = Clue("B1", "extension", ("A1", "B1"), payload=payload)
    step = DeductionStep(1, ("A1",), (), ("B1", "innocent"), clue, KbCounts(4, 0, 2))
    exported = step_to_dict(step)
    assert json.loads(json.dumps(exported)) == exported
    exported["newly_revealed_clue"]["payload"]["items"][0]["cells"].append("A2")
    exported["newly_revealed_clue"]["region_cells"].clear()
    exported["active_clue_ids"].clear()
    assert payload["items"][0]["cells"] == ["A1", "B1"]
    assert step.newly_revealed_clue.region_cells == ("A1", "B1")
    assert step.active_clue_ids == ("A1",)
    assert step_to_dict(step)["newly_revealed_clue"]["region_cells"] == ["A1", "B1"]


def test_empty_trace_and_optional_terminal_fields_serialize_without_fake_data():
    terminal = DeductionStep(2, ("A1", "B1"), (), None, None, KbCounts(4, 0, 3))
    assert trace_to_dicts(()) == []
    records = trace_to_dicts(iter((terminal,)))
    assert records == [step_to_dict(terminal)]
    assert records[0]["verdict"] is None
    assert records[0]["newly_revealed_clue"] is None
    assert records[0]["sat_queries"] == []


@pytest.mark.parametrize("payload", [{"unsupported": object()}, {1: "not a string key"}])
def test_export_rejects_non_plain_payloads_instead_of_stringifying_them(payload):
    clue = Clue("B1", "extension", ("A1",), payload=payload)
    step = DeductionStep(1, (), (), ("B1", "criminal"), clue, KbCounts(4, 0, 1))
    with pytest.raises(TypeError, match="Clue payload"):
        step_to_dict(step)


def test_trace_through_real_loader_engine_encoder_and_dpll():
    order = ("A1", "B1", "A2", "B2")
    statuses = ("innocent", "criminal", "innocent", "criminal")
    names = ("Zoe", "Mike", "Amy", "Ken")
    cells = [
        {
            "id": cell, "name": names[i], "profession": "",
            "status": statuses[i],
            "clue": {
                "type": "fact", "cell": order[(i + 1) % 4],
                "status": statuses[(i + 1) % 4],
            },
        }
        for i, cell in enumerate(order)
    ]
    puzzle = validate_puzzle(parse_payload({
        "id": "trace-chain", "name": "Trace chain", "n": 2,
        "face_up": ["A1"], "cells": cells,
    }))

    def encode_public(state):
        variables = build_var_map(state.cells)
        clauses = [
            tuple(clause)
            for card in state.revealed
            for clause in encode_binary_clue(card.clue, variables)
        ]
        clauses.extend(
            (variables.primary[cell] if status == "criminal" else -variables.primary[cell],)
            for cell, status in state.proved
        )
        return EncodedKB(variables, tuple(clauses), 4, 0, len(clauses))

    agent = LogicAgent(encode_public, solve)

    class PublicOracle:
        def entails(self, state, cell, status):
            classifications = agent.classify(state)
            assert classifications != "INCONSISTENT"
            return classifications.get(cell) == status.upper()

    engine = GameEngine(puzzle, PublicOracle())
    snapshots = []
    assert agent.solve(engine, on_step=lambda step, state: snapshots.append(state)) == "solved"
    records = json.loads(json.dumps(agent.trace_as_dicts()))
    assert [record["verdict"] for record in records] == [
        {"cell": "B1", "status": "criminal"},
        {"cell": "A2", "status": "innocent"},
        {"cell": "B2", "status": "criminal"},
    ]
    assert [record["kb_counts"]["clause_count"] for record in records] == [2, 4, 6]
    for record, snapshot in zip(records, snapshots):
        assert record["newly_revealed_clue"]["id"] == snapshot.revealed[-1].clue.id
        assert record["newly_revealed_clue"]["id"] not in record["active_clue_ids"]
    assert engine.public_state().unsolved == ()
