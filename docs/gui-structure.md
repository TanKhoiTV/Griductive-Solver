# GUI Architecture & Component Structure

This document is the living structural reference for the Griductive Solver GUI (Role B, `§4.1`, `§4.7`).
It describes every GUI-related module, layout region, interaction flow, contract dependency, and test suite currently in the repository.

> **Maintenance Rule (see `AGENTS.md`):** Whenever any GUI module, layout constant, interaction, shortcut, wiring in `Source/main.py`, or GUI test changes, this document **must** be updated in the same change so it continues to reflect the actual codebase.

---

## 1. Architectural Constraints & Stack

- **Stack:** Pygame (`pygame>=2.5.0`), chosen in `docs/decisions/ADR-002-gui-stack.md`.
- **Ownership:** Role B (`@zetomis-was-taken`) owns `/Source/griductive/gui/` and `/Source/main.py` (`.github/CODEOWNERS`).
- **Import Direction:** Strictly one-way: `core` ← `logic` ← `bench` ← `gui`.
- **Boundary 4 Rules (`docs/role-split-and-boundaries.md`):**
  1. GUI renders strictly from `PublicState` and never reads hidden statuses or unrevealed clues.
  2. GUI makes coarse calls only into the Engine (`public_state()`, `submit_verdict()`, `restart()`, `load_puzzle()`) and Logic Agent (`hint()`, `step()`, `solve(..., on_step=...)`).
  3. GUI never constructs CNF clauses, invokes DPLL, or parses clue grammar to infer highlighted regions (clue highlights read `Clue.region_cells` directly).
  4. **Single Reveal Path (ADR-009):** On `ACCEPTED` verdicts or Auto Solve steps, the Engine transitions state and reveals the card atomically. The GUI diffs `state.revealed` to trigger flip animations and never calls a separate reveal API.

---

## 2. File Map

| Path | Purpose |
| :--- | :--- |
| `Source/griductive/gui/__init__.py` | Package entry point exporting public GUI classes and helpers (`__all__`). |
| `Source/griductive/gui/app.py` | Main Pygame application shell (`GriductiveApp`), event loop, state orchestration, and `launch_gui()`. |
| `Source/griductive/gui/board.py` | Grid layout calculator, card renderer, clue-region highlight overlay, and card-flip animator (`BoardRenderer`). |
| `Source/griductive/gui/verdict_panel.py` | Sidebar verdict selection UI (`VerdictPanel`) and structured outcome/refusal feedback (`VerdictFeedback`). |
| `Source/griductive/gui/controls.py` | Top toolbar for the four mandatory game controls (`ControlsBar`): Load, Restart, Hint, Auto Solve. |
| `Source/griductive/gui/clue_view.py` | Multi-line text formatter for revealed `Clue` objects (`format_clue_text()`). |
| `Source/griductive/gui/theme.py` | Centralized window config, color palette, typography sizing context, and layout margin constants. |
| `Source/griductive/gui/assets/fonts/` | Bundled static Google Font `.ttf` files (5 families, 11 weights) matching the typography spec in `DESIGN.md`. |
| `Source/main.py` | Playable application entry point; currently wires `GriductiveApp` with `build_demo_puzzle()`, `DemoEngine`, and `DemoAgent`. |
| `DESIGN.md` | Visual design system (Graphic Realism theme, color tokens, bundled fonts, UI specs, and 60 FPS animations). |
| `docs/decisions/ADR-002-gui-stack.md` | Architecture Decision Record documenting the choice of Pygame and async Auto Solve design. |
| `tests/test_gui_board.py` | Tests board layout ($3\times 3$, $4\times 4$), hit-testing, rendering, clue formatting, and import boundaries. |
| `tests/test_gui_verdict.py` | Tests verdict submission, refusal distinction (`NOT_PROVABLE` vs `CONTRADICTED`), buttons, and shortcuts. |
| `tests/test_gui_card_reveal.py` | Tests single reveal path, flip animation progression, and zero reveals on rejected verdicts. |
| `tests/test_gui_clue_highlight.py` | Tests `Clue.region_cells` highlighting across binary/counting/fact clues and Boundary 4 grammar isolation. |
| `tests/test_gui_controls.py` | Tests Load, Restart, Hint, and Auto Solve buttons, keyboard shortcuts, and state resets. |

---

## 3. Window Layout & Geometry

The application renders into a fixed `1100 × 760` window at `60 FPS` (`WINDOW_WIDTH`, `WINDOW_HEIGHT`, `FPS` in `theme.py`):

```text
+-----------------------------------------------------------------------------+
| Header Banner & ControlsBar                          Rect(0, 0, 1100, 70)   |
|  Title + Subtitle (left) | [LOAD] [RESTART] [HINT] [AUTO SOLVE] (right)     |
+---------------------------------------------------+-------------------------+
|                                                   | Side Panel Container    |
|  BoardRenderer                                    | Rect(800, 90, 260, 620) |
|  Rect(60, 90, 720, 620)                           |  - Game Telemetry (top) |
|                                                   |  - Divider (y = 178)    |
|  - Column headers: A, B, C, ...                   |  - VerdictPanel         |
|  - Row headers:    1, 2, 3, ...                   |    Rect(800,185,260,480)|
|  - N x N Character Cards (name, profession,       |    * Selected card info |
|    coord, status badge, clue / face-down box)     |    * INNOCENT/CRIMINAL  |
|                                                   |    * Feedback box       |
|                                                   |  - Footer badge (bottom)|
+---------------------------------------------------+-------------------------+
```

---

## 4. Module-by-Module Breakdown

### 4.1 `Source/griductive/gui/__init__.py`
Re-exports the public GUI API:
- `BoardRenderer`
- `ControlsBar`
- `GriductiveApp`
- `VerdictFeedback`
- `VerdictPanel`
- `format_clue_text`
- `launch_gui`

### 4.2 `Source/griductive/gui/app.py`
Main orchestrator owning the Pygame window, event loop, and sub-components.

- **Class `GriductiveApp(state=None, engine=None, agent=None)`**
  - **Sub-components:** `board_renderer` (`BoardRenderer`), `verdict_panel` (`VerdictPanel`), `controls_bar` (`ControlsBar`).
  - **State attributes:**
    - `state: PublicState | None`, `_initial_state: PublicState | None`
    - `selected_cell: Cell | None`, `selected_clue: Clue | None`, `highlight_cells: set[str]`
    - `hint_message: str | None`, `is_auto_solving: bool`, `is_running: bool`
  - **State & Interaction Methods:**
    - `set_state(state)` — updates displayed `PublicState` and captures initial baseline if unset.
    - `select_cell(cell)` — selects a card, syncs `verdict_panel`, and sets `highlight_cells` to `set(clue.region_cells)` if revealed or `{cell}` otherwise.
    - `select_clue(clue)` — directly selects a revealed `Clue` and highlights `clue.region_cells`.
    - `submit_verdict(cell, status) -> VerdictResult | None` — calls `engine.submit_verdict(cell, status)`, refreshes `PublicState`, triggers `board_renderer.trigger_card_flip()` for newly revealed cells, and updates `verdict_panel` feedback.
    - `on_auto_solve_step(step, new_state)` — callback handler for Auto Solve; diffs `new_state.revealed` to trigger flip animations and focuses the proved cell.
    - `load_puzzle(puzzle_source=None)` — stops Auto Solve, loads a new `PublicState` (or delegates to `engine.load_puzzle` / `engine.load`), and clears selections, highlights, feedback, and animations.
    - `restart()` — stops Auto Solve, resets engine or restores `_initial_state`, and clears all UI traces.
    - `request_hint()` — queries `agent.hint(state)` (supports tuple, dataclass with `outcome`/`cell`/`forced_cell`, or dict), highlights the forced cell without modifying game state, and sets `hint_message`.
    - `step_auto_solve() -> bool` — advances one solver step via `solver.step(...)`.
    - `start_auto_solve()` / `stop_auto_solve()` — spawns a daemon `threading.Thread` invoking `solver.solve(state, on_step=...)` (falls back to `step_auto_solve()` if only `step` exists).
  - **Rendering & Loop:**
    - `render_frame()`, `_render_header()`, `_render_side_panel()`, `_render_empty_state()`
    - `run(max_frames=None)` — processes `QUIT`, `KEYDOWN`, and left-click `MOUSEBUTTONDOWN` events, renders each frame, and ticks `FPS`.
- **Helper `launch_gui(state=None, engine=None, agent=None)`** — instantiates `GriductiveApp` and calls `run()`.

### 4.3 `Source/griductive/gui/board.py`
Renders the $N \times N$ board, axes, cards, highlights, and flip animations purely from `PublicState`.

- **Class `BoardRenderer(rect=None)`**
  - **Layout & Hit-testing:**
    - `calculate_layout(n)` — computes `pygame.Rect` for every cell (`A1`..`<Col><Row>`) within `self.bounds`, accounting for `GRID_HEADER_SIZE` and `CARD_PADDING`.
    - `cell_at(pos) -> Cell | None` — returns the cell under screen coordinates `pos`.
    - `get_cell_rect(cell) -> pygame.Rect | None` — returns the cached rect for a cell.
  - **Flip Animations:**
    - `trigger_card_flip(cell)` — registers cell animation at progress `0.0`.
    - `is_card_flipping(cell) -> bool` — checks whether a cell is currently flipping.
    - `update_animations(step=0.08)` — advances animation progress (`0.0 → 1.0`); switches from face-down to face-up at midpoint `0.5` with horizontal scale squeeze `abs(1.0 - 2.0 * progress)`.
    - `finish_animations()` — immediately clears active animations.
  - **Static Inspection Helpers:**
    - `is_cell_revealed(cell, state) -> bool`
    - `get_revealed_clue(cell, state) -> Clue | None`
  - **Rendering:**
    - `render(surface, state, highlight_cells=None, selected_cell=None)` — recalculates layout, draws headers and cards, then ticks `update_animations()`.
    - `_render_headers(surface, n)` — draws column letters (`A..`) and row numbers (`1..N`).
    - `_render_card(...)` — draws card background, face-down inner frame, coordinate pill, status badge (`CRIMINAL` / `INNOCENT` / `UNSOLVED`), character name & profession, clue box (`format_clue_text`) or `[ FACE DOWN ]`, and highlight/selection borders.

### 4.4 `Source/griductive/gui/verdict_panel.py`
Handles verdict accusation inputs and visually distinguishes the three engine outcomes.

- **Dataclass `VerdictFeedback` (frozen)**
  - Fields: `cell`, `character_name`, `status`, `verdict`.
  - Computed properties: `title`, `badge_icon`, `message`, `explanation`, `color_border`, `color_bg`.
  - Distinct semantics:
    - `ACCEPTED` → Green (`VERDICT ACCEPTED` / `[PROVEN]`)
    - `NOT_PROVABLE` → Amber (`REFUSAL: NOT PROVABLE` / `[SPECULATIVE]`)
    - `CONTRADICTED` → Crimson (`REFUSAL: CONTRADICTED` / `[CONTRADICTION]`)
- **Class `VerdictPanel(bounds)`**
  - Buttons: `btn_innocent_rect`, `btn_criminal_rect` (enabled only when `selected_cell` is in `state.unsolved` and not in `state.proved`).
  - Methods: `set_selected_cell(cell)`, `set_feedback(feedback)`, `create_feedback(cell, character_name, status, result)`, `handle_click(pos, is_unsolved)`, `handle_key(key, is_unsolved)`, `render(surface, state, mouse_pos)`.
  - Private render helpers: `_render_selected_details`, `_render_action_buttons`, `_render_feedback_box`, `_render_wrapped_text`.

### 4.5 `Source/griductive/gui/controls.py`
Renders and dispatches the four mandatory controls in the top header bar.

- **Class `ControlsBar(bounds)`**
  - Button rects: `btn_load_rect` (`90px`), `btn_restart_rect` (`100px`), `btn_hint_rect` (`90px`), `btn_autosolve_rect` (`130px`), right-aligned with `10px` spacing.
  - `handle_click(pos) -> str | None` — returns `'load'`, `'restart'`, `'hint'`, `'auto_solve'`, or `None`.
  - `handle_key(key) -> str | None` — maps keyboard shortcuts to the same action strings.
  - `render(surface, mouse_pos, is_solving=False, status_message=None)` — renders buttons with hover/active states (`SOLVING...` when active) and optional status/hint banner along the bottom of the header.

### 4.6 `Source/griductive/gui/clue_view.py`
- **`format_clue_text(clue: Clue) -> list[str]`**
  - Converts a `Clue` into concise lines for card display:
    - `fact`: `["FACT:", "<cell> is <STATUS>"]`
    - `same`: `["SAME STATUS:", "<c1> & <c2>"]`
    - `different`: `["DIFFERENT:", "<c1> != <c2>"]`
    - `exactly` / `at_least` / `at_most`: `["<OP> <k>", "in <len> cells"]`
    - Bonus/extension kinds (ADR-004): uppercased kind header + up to 2 `key=value` entries from `clue.payload`.

### 4.7 `Source/griductive/gui/theme.py`
Defines all visual constants:
- **Window:** `WINDOW_WIDTH=1100`, `WINDOW_HEIGHT=760`, `WINDOW_TITLE`, `FPS=60`.
- **Palette:** Deep slate dark theme (`COLOR_BG`, `COLOR_SURFACE`, `COLOR_SURFACE_BORDER`, `COLOR_HEADER_BG`, text colors, card front/back colors).
- **Semantic Status & Feedback:** `COLOR_STATUS_*`, `COLOR_VERDICT_ACCEPTED*`, `COLOR_REFUSAL_NOT_PROVABLE*`, `COLOR_REFUSAL_CONTRADICTED*`.
- **Buttons:** `COLOR_BTN_INNOCENT*`, `COLOR_BTN_CRIMINAL*`, `COLOR_BTN_DISABLED*`, `COLOR_BTN_CONTROL*`.
- **Highlights:** `COLOR_HIGHLIGHT_BORDER` (gold), `COLOR_HIGHLIGHT_FILL` (semi-transparent RGBA gold).
- **Layout:** `GRID_TOP_MARGIN=100`, `GRID_LEFT_MARGIN=60`, `GRID_HEADER_SIZE=32`, `CARD_PADDING=8`, `CARD_CORNER_RADIUS=8`.

### 4.8 `Source/griductive/gui/assets/fonts/`
Static `.ttf` font assets bundled for the Graphic Realism visual design system (`DESIGN.md`, Section 3.2; not yet wired into `theme.py` until the styling PR):
- **Tech Display:** `Oxanium-SemiBold.ttf`, `Oxanium-Bold.ttf`
- **Condensed Wordmark:** `BarlowCondensed-Bold.ttf`, `BarlowCondensed-ExtraBold.ttf`
- **Editorial Serif:** `PlayfairDisplay-Medium.ttf`, `PlayfairDisplay-SemiBold.ttf`
- **UI Geometric Sans:** `SpaceGrotesk-Medium.ttf`, `SpaceGrotesk-Bold.ttf`
- **Technical Monospace:** `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Medium.ttf`, `JetBrainsMono-Bold.ttf`

---

## 5. Entry Point & Demo Wiring (`Source/main.py`)

`Source/main.py` currently bootstraps a standalone playable 3×3 session while the production `GameEngine` (Role A) and `LogicAgent` (Role E) are being finalized:
- `build_demo_puzzle()` — constructs a 3×3 `PublicState` (Alice..Ivy, `A1` initially revealed) with hidden statuses and clues.
- `DemoEngine` — implements `public_state()`, `restart()`, `load_puzzle()`, and `submit_verdict()` with `ACCEPTED`, `CONTRADICTED`, and `NOT_PROVABLE` outcomes.
- `DemoAgent` — implements `hint()`, `step()`, and `solve(state, on_step=...)` with a 0.3s delay per step for visual Auto Solve demonstration.
- `main()` — wires `GriductiveApp(state=initial_state, engine=engine, agent=agent)` and launches `app.run()`.

> When the official `core` engine/loader and `logic` agent land on `main`, `Source/main.py` will be updated to connect them here (and this section must be updated accordingly).

---

## 6. Controls & Keyboard Shortcuts

| Input | Action | Target Component |
| :--- | :--- | :--- |
| Left-click on board cell | Select card (and highlight `Clue.region_cells` if revealed) | `BoardRenderer` → `GriductiveApp.select_cell` |
| Left-click `INNOCENT (I)` / Key `I` | Submit `innocent` verdict for selected unsolved card | `VerdictPanel` → `GriductiveApp.submit_verdict` |
| Left-click `CRIMINAL (C)` / Key `C` | Submit `criminal` verdict for selected unsolved card | `VerdictPanel` → `GriductiveApp.submit_verdict` |
| Left-click `LOAD (L)` / Key `L` | Trigger puzzle load / reset | `ControlsBar` → `GriductiveApp.load_puzzle` |
| Left-click `RESTART (R)` / Key `R` | Restart puzzle to initial state without traces | `ControlsBar` → `GriductiveApp.restart` |
| Left-click `HINT (H)` / Key `H` | Request logical hint from agent | `ControlsBar` → `GriductiveApp.request_hint` |
| Left-click `AUTO SOLVE (A)` / Key `A` or `Space` | Start non-blocking Auto Solve | `ControlsBar` → `GriductiveApp.start_auto_solve` |
| Key `Esc` or Window Close | Quit application | `GriductiveApp.run` |

---

## 7. Core Contracts Consumed (`Source/griductive/core/contracts.py`)

The GUI depends only on the frozen core data structures:
- `Cell`, `Status`, `Verdict`
- `CellInfo`, `Clue`, `RevealedCard`, `PublicState`
- `VerdictResult`
- `DeductionStep`, `KbCounts` (in `app.py` / `main.py` for Auto Solve callbacks)

---

## 8. GUI Test Suite (`tests/`)

| Test File | Scope & Guarantees Checked |
| :--- | :--- |
| `tests/test_gui_board.py` | 3×3 & 4×4 cell layout calculation, `cell_at` hit-testing, full render smoke test, `format_clue_text` across clue kinds, and no `logic` import check. |
| `tests/test_gui_verdict.py` | `VerdictFeedback` messaging/colors for all 3 verdicts, engine submission behavior, button hit-testing, `I`/`C` shortcuts, and Boundary 4 isolation. |
| `tests/test_gui_card_reveal.py` | Single reveal path on manual play & Auto Solve, zero reveals on rejected verdicts, card-flip animation progression (`0.0 → 1.0`), no duplicate reveals, Boundary 4 check. |
| `tests/test_gui_clue_highlight.py` | Region highlighting for binary, counting, and fact clues; `select_clue` direct API; unrevealed card protection; deselection; render with highlights; no grammar parsing in GUI. |
| `tests/test_gui_controls.py` | Hit-testing & shortcuts for all 4 controls, clean restart with no residual trace, hint surfacing (forced & stalled/unknown), Auto Solve stepping, puzzle load reset, Boundary 4 check. |
