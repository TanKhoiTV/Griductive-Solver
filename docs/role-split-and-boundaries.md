# Griductive Solver: project spec, role split and boundaries

**Course:** CSC14003 Introduction to Artificial Intelligence, Project 2
**Duration:** ~3 weeks · Group work · Python · Main algorithms hand-implemented.

This file is the rule source. Each issue cites a clause here, and a clause changes when its owner
changes it.

## Grading criteria (100 pts)

| # | Deliverable | Pts | What earns it |
|---|---|---|---|
| 4.1 | Reimplement game (GUI) | 10 | Grid, coords, names/professions, statuses, face-up/down cards, verdict input, rejection reasons (NOT_PROVABLE / CONTRADICTED), clue highlighting, Load/Restart/Hint/Auto Solve; strict Game Engine vs Logic Agent separation. |
| 4.2 | Automatic logical representation & CNF encoding | 10 | Deterministic var map, clue/region validation, all 6 templates → CNF, verdicts as unit clauses, KBt build, var/clause counts, direct semantic evaluators. |
| 4.3 | DPLL SAT solver | 10 | Unit propagation, conflict detection, deterministic var selection, recursive branching + backtracking, SAT/UNSAT + assignment, decision/propagation/backtrack/runtime stats. |
| 4.4 | Deductive Logic Agent | 20 | Classify every unresolved char (CRIMINAL/INNOCENT/UNKNOWN), forced-only verdicts, clue requests after accepted verdicts, KB updates, deduction trace, separate uniqueness check, hint (must not read hidden solution). |
| 4.5 | Experiments | 10 | 3×3 & 4×4 (5×5 stress): primary/aux vars, clauses, SAT calls, decisions/propagations/backtracks, steps/waves, runtime; report failures/timeouts, do not drop them. |
| 4.6 | Report (PDF) | 30 | Planning & task distribution w/ completion %, problem formulation, CNF derivations (≥1 binary + ≥1 counting clue), algorithms (DPLL, entailment, uniqueness, deduction loop), experiments (tables/charts, observations, failures, limits), references + GenAI appendix. |
| 4.7 | Demo video (5 to 10 min) | 10 | GUI demo + feature presentation (manual play, solvers), narration/subtitles EN or VI, Google Drive link (not YouTube), verified via incognito. |

Constraints: Python source; main algorithms implemented by us (libraries OK for GUI/data
structures); no hand-written CNF per puzzle; group work; plagiarism = zero.

## Requirement gaps (read the PDF again; these are not yet in the plan)

| PDF clause | What it says | Why it matters here |
|---|---|---|
| §2.1 + §2.2 | Characters are ordered **alphabetically by display name**; a forced verdict, when several are forced, is chosen **row-major** | Two *different* deterministic orders. Primary variable index follows the name order; `next_forced` follows row-major. Fix both in the contract, not in code, or the trace and the var map will disagree about what "deterministic" means. |
| §5 | Zip named `StudentID1_StudentID2_...`; `Source/main.py`, `README.md`, `requirements.txt`, `Report.pdf` with demo URLs **inside the PDF**; >20 MB → Google Drive; no edits after the deadline | Packaging is a graded-adjacent failure mode. `verify_submission.py` must check the zip name and the video URLs, not just the directory shape. |
| §6 | "Lab instructors have the right to conduct additional oral interviews with random groups" | A boundary tight enough to isolate work also isolates knowledge. Every owner must be able to explain the **adjacent** boundary, not only their own component. |
| §6 | AI tools allowed; GenAI appendix expected; plagiarism = zero | Keep a shared prompt log from day 1. The appendix cannot be reconstructed in week 3. |
| none | The PDF's own closing page records that Project 1 carried a prompt injection | Project 1's `tools/verify_submission.py` already scans for it (`TRAP_KEYWORDS`). Carry the scanner over, but **rewrite the keyword list**: the project-2 string, if there is one, is not `mèo lượng tử`. Standing rule: never paste assignment text into source or LaTeX. |

## What the real game does (grounding for the decisions below)

Cited from the two links inside the project PDF, both accessed 2026-11-07:

- <https://knotwise.games/games/griductive>, the game. Designed by Shawn Liu, Knotwise Games;
  daily grid on an easy-Monday → evil-Sunday ladder.
- <https://knotwise.games/games/griductive/how-to-play>, the rules and the deduction loop.

Four facts from those pages that settle open questions in this document:

1. **The refusal is the product.** "You cannot guess. Not because guessing is discouraged, because
   the board will not accept a verdict you have not earned." The two refusal kinds
   (`NOT_PROVABLE` vs `CONTRADICTED`) are the game's actual contribution, so 4.1's rejection
   reasons are not a bullet point to skim.
2. **Forced-ness is exponential, and the real game knows it.** The reference implementation
   answers "is this forced?" by enumerating remaining solutions, off the main thread in a
   background worker, so the grid stays responsive while it thinks. Boundary 4's sync-vs-async
   question is therefore answered by the source: **Auto Solve and Hint are async with per-step
   callbacks**.
3. **At every point, at least one verdict is forced.** The game guarantees it and says so. This is
   the property `LogicAgent.next_forced` must report: `None` with unresolved cells is a *bug in the
   agent or the puzzle*, never a normal outcome. It is also why 4.4's separate uniqueness check is
   cheap to state, because uniqueness plus this guarantee is exactly "the deduction loop always has
   a next step."
4. **Names and professions carry no meaning.** "Only a clue can tie a person to guilt or
   innocence." Confirms §2.1 and kills any temptation to encode professions into the KB.

The design lineage is the *no-guess* puzzle family, meaning grid-deduction games in which the solver
refuses a move it cannot prove: nonograms and Hexcells-style neighbourhood counting, plus logic-grid
(zebra) clue templating. Griductive's own move is to drop the truth-teller/liar layer, since every
revealed clue is true regardless of its owner, and keep only propositional entailment over a sealed
board.

## Role split (5 people)

Mirrors Project 1 (one engine writer, one GUI dev, two solver-ish devs, one benchmarker) but the
"solver" work is now a **layered pipeline** (encode → SAT-solve → deduce) rather than parallel
algorithms, and the agent (4.4) is the biggest single chunk.

| Role | Owner | Scope | Graded items |
|---|---|---|---|
| **A: Engine and puzzle data** | TanKhoiTV | Complete puzzle, hidden solution, unrevealed clues, loader/validation, `PublicState` and the Engine public API, hidden-status access discipline, CI, `CONTRIBUTING.md`. Owns the contract that all four layers import. | 4.1 (engine half), foundations |
| **B: GUI, demo and packaging** | zetomis-was-taken | Grid, coords, names/professions, statuses, face-up/down cards, verdict input, rejection reasons, clue highlighting, Load/Restart/Hint/Auto Solve, demo video, `verify_submission.py`, the submission zip. | 4.1 (GUI), 4.7 |
| **C: Encoder, extensions and report** | aFlyingSeal | Deterministic var map, clue/region validation, 6 templates → CNF, verdicts as unit clauses, KBt build, counts, semantic evaluators, ≥2 extensions, LaTeX skeleton and report integration. | 4.2, 4.6 |
| **D: DPLL and experiments** | Alexvuong2006 | DPLL (unit propagation, conflict, deterministic selection, branching/backtracking, SAT/UNSAT + assignment, stats) + the bench runner over 3×3/4×4/5×5, metrics tables/charts, puzzle set and provenance. | 4.3, 4.5 |
| **E: Deductive agent and contract tests** | BinElvan3126 | The agent (classify, forced-only, clue requests, KB updates, deduction trace, uniqueness, hint) + the contract tests that enforce every boundary. | 4.4 |

Load: A foundations and CI · B 4.1 GUI, 4.7 and packaging · C 4.2 and 4.6 · D 4.3 and 4.5 · E 4.4.

Notes:

- **The agent goes to E (decided).** Four reasons, in order of weight:
  1. **It restores two-person ownership of the boundary 4.1 grades hardest.** A produces
     `PublicState`; E consumes it and writes the AST test proving E never peeked. Producer, consumer
     and referee are three roles instead of one, which is the adversarial check that disappeared
     when the agent sat inside A.
  2. **The agent is the report's Algorithms section.** 4.6 asks for entailment classification, the
     uniqueness check and the deduction loop; 4.4 asks for the code that does them. One person, one
     mental model, no drift between the trace in the PDF and the trace in the program.
  3. **It fills E's dead week.** E was otherwise back-loaded into W3, so W2 had nothing in it that
     was E's. The agent is W2 work, which makes the load curve continuous instead of a late spike.
  4. **Architecturally, the agent is the integrator.** It sits downstream of Engine (B1) and Encoder
     (B2), which is where E already was.
- **Three conditions on that split.** (a) E is one of the two strongest coders in the group, which is
  settled. (b) A freezes `PublicState` and the Engine public API by the **end of W1**, since it is
  the single hardest dependency in the plan and E is blocked on it. (c) Packaging,
  `verify_submission.py` and the zip belong to B, or E ends up doing three jobs in W3.
- **The report is tracked as one parent issue with one issue per section**, each owned by the person
  whose component it documents. C owns the skeleton, the integration and the completion table.
- A's graded items undersell its real load: contracts, loader, puzzle format and ADR-003 all land in
  W1, and everything downstream blocks on them. 4.6 grades completion *percentages*, so A's share is
  argued against foundation work rather than against graded bullets. Otherwise the fairness table
  reads as if A did a fifth of the work.
- The freed agent work moved 20 pts off D, so D takes 4.5 (bench). D also writes `logic/dpll.py`,
  which is the only module besides `bench/` allowed to read a clock.
- C carries 4.2 and 4.6 together, which is deliberate: the encoder derivations are the hardest part
  of the report, and the person who wrote the encoding is the only one who can derive it honestly.
- Extensions (≥2) are chosen by C early, since they affect both the encoder and the report.

## Parallels with Project 1 (what to repeat, deliberately)

Project 1 worked because the process was **objectified in the repo**, not because people got along.
Nine artifacts carried it, and each one transfers almost mechanically. Reuse the artifact, not the
memory of it.

| # | Project 1 artifact | What it bought | Project 2 translation |
|---|---|---|---|
| 1 | `docs/contracts.md`, one frozen file, every frozen type defined once | Nobody re-litigates a type mid-week | `Source/griductive/core/contracts.py` holds `PublicState`, `VerdictResult`, `Clue`, `EncodedKB`, `SATResult`, `DeductionStep`, `RunCounts`, `RunResult`: once, and nowhere else |
| 2 | Per-clause ownership table with `Decided by` / `Written by` / `Issue`, where the first two **differ** (stage schema decided by one person, written by another) | A non-owner can draft; the decider stays accountable | Boundary 2 has two owners by construction (C defines the output format, D defines `solve()`). Keep the two-column split, since it is what makes a 5-way contract reviewable. |
| 3 | `tests/test_contract.py`, AST enforcement of `FROZEN_DEFINITIONS`, `FORBIDDEN_IMPORTS`, `SYSPATH_ALLOWED`, `CLOCK_ALLOWED`, `ALLOCATOR_ALLOWED`, `STAGE_KEYS` | Boundaries were **code**, not etiquette: a violation failed on that PR | Same six checks on `core ← logic ← bench ← gui`, plus an AST scan that `logic/` never reaches hidden status or unrevealed clue content. This is the test that replaces A's missing adversarial reviewer. |
| 4 | 10 ADRs, one per delegated decision, **one ADR per PR**, owner writes it, each with Alternatives and Cons | Nine independent PRs from day 1, converged without a meeting | The 9 delegated decisions below become ADR-002 to ADR-010. Keep the Alternatives-and-Cons format, since that is what made them reviewable rather than announcements. |
| 5 | One concern per PR, `Closes #n` **on its own line**, a 3-line PR template ending "nothing frozen changed without the owning issue" | Merge gate stays cheap; history reads as a list of decisions | Copy `.github/pull_request_template.md` nearly verbatim. |
| 6 | CI = `ruff` + `verify_submission.py` + `pytest`, on 3.11 and 3.12 | `main` never red, so nobody blocks on a broken base | Identical, plus a determinism test: same puzzle → identical `RunCounts` across 3 runs. That is 4.5 enforced in CI instead of discovered in the report. |
| 7 | Measurement protocol: window opens inside `solve()` with loading excluded; median-of-3; counts asserted identical; failures render `-`, never `0` or `-1` | The report's numbers survive scrutiny | Boundary 5 is a word-for-word port. Keep `-`-not-zero: it is the difference between "timeout" and "this algorithm looks broken." |
| 8 | Provenance discipline: `CREDITS.md`, a transcription tool, and a published audit where **one of six claims survived** | A benchmark that cannot be wrong in a way that reads as a result | D owns puzzle provenance (`core/puzzles/` and `CREDITS.md`). Same rule: a puzzle that does not load is never committed, because `UNSOLVABLE` across the board would read as a finding about DPLL. |
| 9 | Report: LaTeX skeleton plus `export_latex_table()` / `plot_benchmark_results()`; each owner writes their own section; one person owns skeleton and integration | 30 pts written in parallel, tables refresh themselves | Identical, plus the GenAI appendix as its own artifact, drafted from a log the team keeps from day 1. Reconstructing prompts in week 3 is the usual failure. |

Two structural lessons that are easy to miss:

- **Freeze shapes, not behaviour.** Project 1 froze `State`, `Stage`, `Counts`, `Stats` and
  `SearchResult`, but deliberately left `Board` beside its transition model. That is why the engine
  could be written in week 2 without unfreezing anything. Project 2's analogue: freeze the
  dataclasses above, and leave `LogicAgent.step()` semantics to E's ADR.
- **Skipping is not passing.** `test_contract.py`'s `_skip_unless_package()` exists because an empty
  directory made three checks pass vacuously. Project 2's equivalent trap is the Engine↔Agent test:
  if `PublicState` does not exist yet, the AST scan must **fail with a reason**, not green-skip.

Where the parallel does *not* transfer:

1. **Load concentration.** Project 1's commit spread was 53 / 22 / 13 / 4 / 3 / 2 across all refs,
   where one person carried contracts, core, review and merging and was the critical path for three
   weeks. Project 2 deliberately spreads the four graded algorithm items across four people, but A
   still owns the foundation everything blocks on. Name it, watch it.
2. **4.1 must ship this time.** Project 1's README still reads "the GUI (#28) is not in" while a
   `feat/gui` branch exists. Project 2 puts 4.1 (10) *and* 4.7 (10) on the GUI, and the video is the
   only way either is earned. B is not a spare role.
3. **Oral interviews punish sharp boundaries.** Mitigation is the demo video: build it incrementally
   from week 2 so the narration is written by the people who have to defend it.

## Interface boundaries (proposed, not frozen)

Each boundary becomes a clause in this file, or an ADR, after discussion. Discussion order:
6 → 1 → 2 → 3 → 4 → 5.

### Boundary 6: puzzle and clue data format (input to Engine and Encoder)

Owner: A. Underpins everything.

- JSON schema: `{id, name, n, cells:[{id, name, profession, status, clue}], face_up:[cell ids]}`.
- Clue variants: `FACT {cell, status}`, `SAME/DIFFERENT {cell_a, cell_b}`,
  `EXACTLY/AT_LEAST/AT_MOST {k, region}`, extension `{type, ...}`.
- Region: `{type: "row"|"column"|"neighbors"|"cells", ...}`.
- Open: hidden `status` is Engine-only (enforce via contract test); `face_up` as list vs boolean;
  var-map ordering by `(name, cell_id)`; cell id scheme = `ColumnLetter + RowNumber`.

### Boundary 1: Engine and Agent (the hard architectural rule)

Owner: A defines; E consumes **and** enforces. Agent receives **only** public state; Engine owns
hidden solution and unrevealed clues.

```python
@dataclass(frozen=True)
class PublicState:
    n: int
    cells: tuple[CellInfo, ...]          # id, name, profession; no status, no clue
    revealed: tuple[RevealedCard, ...]   # cell, status, clue
    proved: tuple[tuple[Cell, Status], ...]
    unsolved: tuple[Cell, ...]

class GameEngine:
    def public_state(self) -> PublicState: ...
    def submit_verdict(self, cell, status) -> VerdictResult: ...  # ACCEPTED / NOT_PROVABLE / CONTRADICTED
    def reveal_clue(self, cell) -> Clue: ...                     # valid only after ACCEPTED
    def unsolved_cells(self) -> tuple[Cell, ...]: ...
```

Open: whether `PublicState` carries names/professions or only ids (recommend minimal for Agent,
separate metadata for GUI); whether status is marked visible on accept with the clue retrieved
separately; single-threaded assumption; how to enforce that Agent never reads hidden state (contract
test).

### Boundary 2: Encoder and DPLL

Owner: C (output format) + D (solver API). Agree on the CNF representation.

```python
@dataclass(frozen=True)
class EncodedKB:
    var_map: VarMap          # primary: dict[Cell,int] (1-based), aux_start, total_vars
    clauses: tuple[tuple[int, ...], ...]   # CNF, 1-based signed ints
    primary_vars: int
    aux_vars: int
    clause_count: int

def solve(cnf, n_vars, assumptions=()) -> SATResult:   # SATResult: status, assignment, stats
```

Open: 1-based vs 0-based var indexing (recommend 1-based); assumptions as temporary units retracted
between calls, not counted in `clause_count`; DPLL recording its own runtime (4.3 requires it) vs
Bench measuring wall clock, which must be labelled distinctly; stateless function vs instance.

### Boundary 3: Agent and Engine (clue reveal and deduction loop)

Owner: E. Consumes Engine (B1) and Encoder (B2). Because E also authors the AST test for B1, the
rule "the agent may not reach hidden state" is enforced by the same person it binds, which is only
sound because A owns the other side.

```python
@dataclass(frozen=True)
class DeductionStep:
    step: int
    active_clue_ids: tuple[str, ...]
    sat_queries: tuple[SatQuery, ...]     # cell, assumed status, SAT/UNSAT
    verdict: tuple[Cell, Status] | None
    newly_revealed_clue: Clue | None
    kb_counts: ...  # vars/clauses

class LogicAgent:
    def classify(self, state) -> dict[Cell, Status]: ...
    def next_forced(self, state) -> Cell | None: ...
    def step(self, engine) -> DeductionStep | None: ...
    def solve(self, engine) -> SolveResult: ...          # solved/unknown/inconsistent/contradicted
    def uniqueness_check(self, kb) -> bool: ...
    def hint(self, state) -> HintResult: ...             # forced_cell, clue_id, clue_cells
```

Open: Agent owns KBt (not Engine); INCONSISTENT as terminal result vs exception; trace
serialization format (dataclass with `to_dict()`); `HintResult` field set.

### Boundary 4: GUI, Engine and Agent

Owner: B. Coarse entry points only (mirrors Project 1).

- GUI → Engine: load puzzle, `public_state()`, `submit_verdict()`, `reveal_clue()`.
- GUI → Agent: `hint()`, `solve()` with progress callbacks.
- GUI never builds CNF or calls DPLL.

Open: Auto Solve sync vs async with a per-step callback (the reference game runs it async, see
above); clue highlighting data-provided (Clue carries `region_cells`) vs GUI-derived (recommend
data-provided); who triggers `reveal_clue` in manual vs Auto Solve, to avoid double-reveal.

### Boundary 5: Bench and everything else

Owner: D. Measures around a full solve.

```python
@dataclass(frozen=True)
class RunCounts:
    primary_vars, aux_vars, clauses, sat_calls,
    decisions, propagations, backtracks,
    deduction_steps, reveal_waves, runtime_s

@dataclass(frozen=True)
class RunResult:
    puzzle_id: str
    status: Literal["solved","unknown","inconsistent","timeout","error"]
    counts: RunCounts
    error_message: str | None
```

- 3 runs, median for time/memory, assert counts identical; failures and timeouts reported, never
  dropped; render `-` on error, never 0.
- Open: what counts as one SAT call (every DPLL invocation, including entailment checks; recommend
  yes); runtime scope (per-call / per-step / per-puzzle, labelled distinctly); puzzle set provenance
  (D, under `core/puzzles/` plus `CREDITS.md`); cap values for the 5×5 stress case.

## Cross-cutting contract tests (mirroring Project 1)

- Frozen types defined once in named modules.
- Import direction: `core` ← `logic` ← `bench` ← `gui`.
- `sys.path` mutation only in `main.py` / `pytest.ini` / CI.
- Clocks (`time`) only in `bench` + `logic/dpll.py`; allocators (`tracemalloc`) only in `bench`.
- `logic/` must not reference puzzle hidden fields (AST scan).
- Puzzle files match the frozen schema, with no derived or cached fields.

## Settled decisions (record now)

| Decision | Resolution | Recorded as |
|---|---|---|
| Report language | Vietnamese, with EN terms in parentheses on first use | `docs/decisions/ADR-001-report-language.md` (C drafts) |
| Workflow and conventions | Standard, as in Project 1 | `CONTRIBUTING.md` (A writes) |

## Delegated decisions (owner writes the ADR, no meeting debate)

| # | Decision | Owner | ADR |
|---|---|---|---|
| 1 | GUI stack | B | ADR-002 |
| 3 | Puzzle data format and loader | A | ADR-003 |
| 4 | Which ≥2 extensions | C | ADR-004 |
| 5 | Cardinality encoding | C | ADR-005 |
| 6 | DPLL var selection | D | ADR-006 |
| 7 | Hint strategy | E | ADR-007 |
| 8 | Uniqueness check method | E | ADR-008 |
| 9 | Auto Solve semantics | E, with B reviewing the async surface | ADR-009 |
| 10 | Team folder name | A | (config only) |

## Suggested timeline (3 weeks)

| Milestone | Week | Focus |
|---|---|---|
| M1: Contract and scaffold | W1 | ADRs, frozen contract, puzzle format and loader, engine public API, CI green. |
| M2: Logic core | W2 | Encoder (6 plus extensions) is C's, DPLL is D's, agent is E's. A's `PublicState` and engine API must be frozen before E starts; the AST boundary test is E's first PR. |
| M3: GUI and integration | W2.5 | GUI on the stack chosen in ADR-002, clue highlighting, controls, Engine↔Agent wiring, Auto Solve. |
| M4: Experiments and report | W3 | Bench runs, tables and figures, report sections, video. |
| M5: Submission | W3.5 | Packaging, verification, final review, submit. |

## State of play

- Roles are assigned: A TanKhoiTV, B zetomis-was-taken, C aFlyingSeal, D Alexvuong2006,
  E BinElvan3126.
- The backlog is 43 work issues across five milestones, plus tracking umbrellas, all with one owner
  each and dependencies wired.
- Neither branch protection nor rulesets are available on a private repo on the free plan, so "main
  never red" rests on CI plus the PR template rather than on enforcement.
- Blocking first: `PublicState` and the Engine public API (A), and the schema spellings in ADR-003.

## Immediate asks

1. A lands `core/contracts.py` and the enforcement suite owner is E, in the **first** PRs, before
   any feature branch. Project 1's #8 did this and every later PR inherited it.
2. Owners start their ADR PRs in parallel from day 1 (9 independent PRs).
3. A writes `CONTRIBUTING.md` and the PR template; C drafts ADR-001.
4. Fix the two deterministic orders (alphabetical variable map, row-major `next_forced`) in the
   contract, not in code.
5. Start the GenAI prompt log and the demo video in week 2. Port `verify_submission.py` with a
   **new** `TRAP_KEYWORDS` list, plus zip-name and video-URL checks.
