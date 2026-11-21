"""Tests for the no-guess Agent and its public Engine boundary."""

from itertools import product

import pytest

from griductive.core.contracts import (
    CellInfo,
    Clue,
    EncodedKB,
    PublicState,
    RevealedCard,
    SATResult,
    SatStats,
    VarMap,
    VerdictResult,
    primary_order,
)
from griductive.logic.agent import LogicAgent

CELLS = (
    CellInfo("A1", "Zoe", ""),
    CellInfo("B1", "Mike", ""),
    CellInfo("A2", "Amy", ""),
    CellInfo("B2", "Ken", ""),
)


def public_state(revealed=(), unsolved=("B2", "A2", "B1")):
    return PublicState(2, CELLS, revealed, (("A1", "innocent"),), unsolved)


def encode_facts(state):
    """Translate the fact clues used in these tests into unit clauses."""
    variables = {cell: i for i, cell in enumerate(primary_order(state.cells), start=1)}
    facts = [(card.clue.region_cells[0], card.clue.status) for card in state.revealed]
    clauses = tuple(
        (variables[cell] if status == "criminal" else -variables[cell],)
        for cell, status in [*state.proved, *facts]
    )
    return EncodedKB(VarMap(variables, 5, 4), clauses, 4, 0, len(clauses))


def truth_table_solve(clauses, n_vars, assumptions=()):
    stats = SatStats(0, 0, 0, 0.0)
    formula = (*clauses, *((literal,) for literal in assumptions))
    for assignment in product((False, True), repeat=n_vars):
        if all(
            any(assignment[abs(lit) - 1] == (lit > 0) for lit in clause)
            for clause in formula
        ):
            return SATResult("SAT", assignment, stats)
    return SATResult("UNSAT", None, stats)


class EngineStub:
    def __init__(self, state, after_acceptance=None, rejection=None):
        self.state = state
        self.after_acceptance = after_acceptance or {}
        self.rejection = rejection
        self.submitted = []

    def public_state(self):
        return self.state

    def submit_verdict(self, cell, status):
        self.submitted.append((cell, status))
        if self.rejection:
            return VerdictResult(cell, self.rejection)
        card = RevealedCard(cell, status, self.after_acceptance[cell])
        self.state = PublicState(
            self.state.n,
            self.state.cells,
            (*self.state.revealed, card),
            (*self.state.proved, (cell, status)),
            tuple(remaining for remaining in self.state.unsolved if remaining != cell),
        )
        return VerdictResult(cell, "ACCEPTED", status, revealed=card.clue)


def test_classifies_every_unsolved_cell_and_prefers_row_order():
    state = public_state()

    def encode(state):
        kb = encode_facts(state)
        # B1 and A2 are forced, while B2 is free. Keep name and grid order distinct.
        variables = kb.var_map.primary
        assert variables["A2"] < variables["B1"]
        clauses = (*kb.clauses, (variables["B1"],), (-variables["A2"],))
        return EncodedKB(kb.var_map, clauses, 4, 0, len(clauses))
    agent = LogicAgent(encode, truth_table_solve)

    assert agent.classify(state) == {"B1": "CRIMINAL", "A2": "INNOCENT", "B2": "UNKNOWN"}
    assert agent.next_forced(state) == ("B1", "criminal")


def test_solving_reuses_only_fresh_public_state_after_each_reveal():
    first = Clue("A1", "fact", ("B1",), status="criminal")
    reveals = {
        "B1": Clue("B1", "fact", ("A2",), status="innocent"),
        "A2": Clue("A2", "fact", ("B2",), status="criminal"),
        "B2": Clue("B2", "fact", ("A1",), status="innocent"),
    }
    state = public_state((RevealedCard("A1", "innocent", first),))
    engine = EngineStub(state, reveals)
    agent = LogicAgent(encode_facts, truth_table_solve)
    events = []

    def record(event, snapshot):
        events.append((event, snapshot))

    assert agent.classify(state)["A2"] == "UNKNOWN"
    assert agent.solve(engine, on_step=record) == "solved"
    assert engine.submitted == [("B1", "criminal"), ("A2", "innocent"), ("B2", "criminal")]
    assert [event.step for event, _ in events] == [1, 2, 3]
    assert [event.active_clue_ids for event, _ in events] == [
        ("A1",), ("A1", "B1"), ("A1", "B1", "A2")
    ]
    assert [event.newly_revealed_clue for event, _ in events] == list(reveals.values())
    assert [snapshot.unsolved for _, snapshot in events] == [("B2", "A2"), ("B2",), ()]
    assert events[0][0].sat_queries[0].result == "UNSAT"
    assert events[0][0].kb_counts.clause_count == 2


@pytest.mark.parametrize("rejection", ["NOT_PROVABLE", "CONTRADICTED"])
def test_stops_after_rejection_without_emitting_a_reveal(rejection):
    clue = Clue("A1", "fact", ("B1",), status="criminal")
    state = public_state((RevealedCard("A1", "innocent", clue),))
    engine = EngineStub(state, rejection=rejection)
    agent = LogicAgent(encode_facts, truth_table_solve)

    def unexpected_step(event, snapshot):
        pytest.fail("A rejected verdict cannot emit a step")

    assert agent.solve(engine, on_step=unexpected_step) == rejection
    assert engine.submitted == [("B1", "criminal")]
    assert engine.public_state() is state


def test_does_not_submit_a_verdict_when_all_cells_are_unknown():
    engine = EngineStub(public_state())
    agent = LogicAgent(encode_facts, truth_table_solve)

    assert agent.next_forced(engine.public_state()) is None
    assert agent.solve(engine) == "unknown"
    assert not engine.submitted


@pytest.mark.parametrize("unsolved", [("B1",), ()])
def test_inconsistent_knowledge_takes_precedence_over_solved_or_forced(unsolved):
    clue = Clue("A1", "fact", ("A1",), status="criminal")
    state = public_state((RevealedCard("A1", "innocent", clue),), unsolved)
    engine = EngineStub(state)
    agent = LogicAgent(encode_facts, truth_table_solve)

    assert agent.classify(state) == "INCONSISTENT"
    assert agent.solve(engine) == "inconsistent"
    assert not engine.submitted


def test_trace_is_recorded_without_a_callback_and_exports_current_step_knowledge():
    first = Clue("A1", "fact", ("B1",), status="criminal")
    reveals = {
        "B1": Clue("B1", "fact", ("A2",), status="innocent"),
        "A2": Clue("A2", "fact", ("B2",), status="criminal"),
        "B2": Clue("B2", "fact", ("A1",), status="innocent"),
    }
    engine = EngineStub(public_state((RevealedCard("A1", "innocent", first),)), reveals)
    agent = LogicAgent(encode_facts, truth_table_solve)

    assert agent.trace == ()
    assert agent.solve(engine) == "solved"
    assert isinstance(agent.trace, tuple)
    assert [event.verdict for event in agent.trace] == engine.submitted
    assert [event.step for event in agent.trace] == [1, 2, 3]
    assert [len(event.sat_queries) for event in agent.trace] == [6, 4, 2]
    assert [event.kb_counts.clause_count for event in agent.trace] == [2, 4, 6]
    assert [event.active_clue_ids for event in agent.trace] == [
        ("A1",), ("A1", "B1"), ("A1", "B1", "A2")
    ]
    assert [event.newly_revealed_clue for event in agent.trace] == list(reveals.values())
    for event in agent.trace:
        cell, status = event.verdict
        opposite = "innocent" if status == "criminal" else "criminal"
        assert any(
            query.cell == cell and query.assumed == opposite and query.result == "UNSAT"
            for query in event.sat_queries
        )
    exported = agent.trace_as_dicts()
    assert exported[0]["verdict"] == {"cell": "B1", "status": "criminal"}
    exported[0]["sat_queries"].clear()
    assert len(agent.trace_as_dicts()[0]["sat_queries"]) == 6


def test_callback_reads_the_same_accepted_record_even_if_presentation_fails():
    clue = Clue("A1", "fact", ("B1",), status="criminal")
    state = public_state((RevealedCard("A1", "innocent", clue),), ("B1",))
    reveal = Clue("B1", "fact", ("A1",), status="innocent")
    engine = EngineStub(state, {"B1": reveal})
    agent = LogicAgent(encode_facts, truth_table_solve)

    def failed_callback(event, snapshot):
        assert agent.trace == (event,)
        assert snapshot.unsolved == ()
        assert agent.trace_as_dicts()[0]["newly_revealed_clue"]["id"] == "B1"
        raise RuntimeError("presentation failed")

    with pytest.raises(RuntimeError, match="presentation failed"):
        agent.solve(engine, on_step=failed_callback)
    assert agent.trace[0].verdict == ("B1", "criminal")
    assert engine.submitted == [("B1", "criminal")]


@pytest.mark.parametrize("outcome", ["solved", "unknown", "inconsistent", "NOT_PROVABLE",
                                     "CONTRADICTED"])
def test_each_solve_resets_trace_and_terminal_or_rejected_moves_add_no_record(outcome):
    clue = Clue("A1", "fact", ("B1",), status="criminal")
    state = public_state((RevealedCard("A1", "innocent", clue),), ("B1",))
    agent = LogicAgent(encode_facts, truth_table_solve)
    engine = EngineStub(state, {"B1": clue})
    assert agent.solve(engine) == "solved"
    previous_trace = agent.trace
    assert len(previous_trace) == 1

    if outcome in {"NOT_PROVABLE", "CONTRADICTED"}:
        next_engine = EngineStub(state, rejection=outcome)
    elif outcome == "inconsistent":
        conflict = Clue("A1", "fact", ("A1",), status="criminal")
        next_engine = EngineStub(public_state((RevealedCard("A1", "innocent", conflict),)))
    else:
        next_engine = EngineStub(public_state(unsolved=() if outcome == "solved" else ("B1",)))
    assert agent.solve(next_engine) == outcome
    assert agent.trace == ()
    assert agent.trace_as_dicts() == []
    assert len(previous_trace) == 1
