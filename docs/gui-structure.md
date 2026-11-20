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
| `Source/griductive/gui/app.py` | Main Pygame application shell (`GriductiveApp`), event loop, state orchestration, menu music lifecycle syncing, and `launch_gui()`. |
| `Source/griductive/gui/audio/__init__.py` | Menu background music controller (`MenuMusicController`, `MENU_MUSIC_PATH`) playing `Everything Is Here It Can Be Said That Nothing Is Here Too.mp3` strictly once per launch on the Start Menu (`loops=0`) with fade-in/out, session single-play tracking, and headless CI resilience. |
| `Source/griductive/gui/audio/music/` | Bundled Start Menu background music track (`Everything Is Here It Can Be Said That Nothing Is Here Too.mp3`). |
| `Source/griductive/gui/avatar.py` | Procedural gender-aware character avatar generator & cached Pygame geometric renderer (`GenderPredictor`, `AvatarProfile`, `AvatarRenderer`, `predict_gender`, `generate_avatar_profile`, `render_avatar_surface`, `draw_avatar`). |
| `Source/griductive/gui/board.py` | Grid layout calculator, card renderer (with procedural character portraits), clue-region highlight overlay, and card-flip animator (`BoardRenderer`). |
| `Source/griductive/gui/verdict_panel.py` | Sidebar dossier inspector (with `62×62` tactical portrait), verdict selection UI (`VerdictPanel`), and structured outcome/refusal feedback (`VerdictFeedback`). |
| `Source/griductive/gui/controls.py` | Top toolbar for the four mandatory game controls (`ControlsBar`): Load, Restart, Hint, Auto Solve. |
| `Source/griductive/gui/clue_view.py` | Multi-line text formatter for revealed `Clue` objects (`format_clue_text()`). |
| `Source/griductive/gui/theme.py` | Centralized window config, Graphic Realism color tokens, layout constants, and cached `load_font()` loader with `SysFont` fallback. |
| `Source/griductive/gui/primitives.py` | Procedural Pygame drawing helpers (`draw_crosshair`, `draw_crosshairs`, `draw_reticle`, `draw_keycap`, `draw_diagonal_stripes`, `draw_pixel_loader`). |
| `Source/griductive/gui/fx.py` | Deterministic 60 FPS mechanical-optical animation helpers: easing (`ease_out_expo`, `ease_out_cubic`, `ease_in_out_cubic`, `quantized_step`), staggered window mapping (`sub_progress`), interpolation, menu/transition phase timing budgets, card-flip/flash seam, shake, amber pulse, and breathing math. |
| `Source/griductive/gui/menu.py` | Full-viewport Graphic Realism Start Menu (`StartMenu`, `MenuAction`, `EYEBROW_TEXT`) with `START` and `EXIT` controls, Swiss-poster wordmark, minimalist right-wing Obsidian logic-matrix focal card, slow `2.4 s` strictly sequential boot reveal (Title L→R → Subheading → Buttons Top→Bottom → Periphery), unified keyboard-style fixed button geometry (no push-out shift), press recoil, click pulse, and calm `2.4 s` ambient deduction patrol. |
| `Source/griductive/gui/puzzle_selector.py` | Full-viewport Graphic Realism Puzzle Selector (`PuzzleSelectorMenu`, `SelectorAction`) shown after the Main Menu, listing puzzles discovered from `Source/griductive/core/puzzles/` with `DEPLOY`/`BACK` controls, once-per-launch `450 ms` staggered cascade entrance with alpha fade and slide, `120 ms` reticle lock-on snap, `160 ms` optical cyan wireframe scanline, `70 ms` per-row hover blends, pointer press recoil, `180 ms` confirm pulse, `1.8 s` breathing status pips, and `3.0 s` ambient wireframe radar preview. |
| `Source/griductive/gui/transitions.py` | Unified 60 FPS 3-phase full-screen slide transition engine (`SceneTransition`, `TransitionConfig`, `TransitionFrame`, `TransitionPhase`, `TransitionDirection`, `DEFAULT_TRANSITION_CONFIG`, `TRANSITION_RENDERERS`) implementing `Enter (Slide In) → Hold (Load) → Exit (Slide Out)` across all screen flows (`slide_curtain`, `none`). |
| `Source/griductive/gui/overlays.py` | Full-width Marathon-style modal banners (`ModalOverlay`, `PuzzleOption`, `SolvedStats`): Puzzle Solved, Load Puzzle Picker, Pause Menu (`Continue` / `Puzzle Selector` / `Main Menu`), Confirm Exit, and Confirm Restart with `180 ms` wipe animation. |
| `Source/griductive/gui/assets/fonts/` | Bundled static Google Font `.ttf` files (5 families, 11 weights) wired into `theme.load_font()`. |
| `Source/griductive/core/puzzles/` | ADR-003 JSON puzzle archive files (`01_sector_alpha_3x3.json` through `12_sector_mu_5x5.json`). |
| `Source/main.py` | Playable application entry point; discovers ADR-003 JSON puzzles from `Source/griductive/core/puzzles/` and auto-wires official `GameEngine` (Role A) & `LogicAgent` (Role E) when present on `main`, with a true-entailment fallback runtime (`LoadedPuzzle`, `load_puzzle_file()`, `DemoEngine`, `DemoAgent`, `build_runtime()`). |
| `DESIGN.md` | Visual design system (Graphic Realism theme, color tokens, bundled fonts, UI specs, and 60 FPS animations). |
| `docs/avatar-system.md` | Usage guide, fallback configuration, error handling, edge cases, and performance notes for the procedural character avatar module. |
| `docs/decisions/ADR-002-gui-stack.md` | Architecture Decision Record documenting the choice of Pygame and async Auto Solve design. |
| `tests/test_gui_theme_primitives.py` | Tests Graphic Realism tokens, geometry constants, `load_font()` (all 11 fonts + cache + fallback), and headless rendering of procedural primitives. |
| `tests/test_gui_avatar.py` | Tests `gender-guesser` name normalization & prediction, configurable fallbacks (`neutral`/`male`/`female`/`seeded`), deterministic trait seeding, theme-tokenized palettes, all 15 hair & 9 shirt geometric styles, LRU surface caching & `pygame.quit()` survival, batch/cached performance, and Boundary 4 isolation. |
| `tests/test_gui_board.py` | Tests board layout ($3\times 3$, $4\times 4$), hit-testing, rendering, clue formatting, and import boundaries. |
| `tests/test_gui_verdict.py` | Tests verdict submission, refusal distinction (`NOT_PROVABLE` vs `CONTRADICTED`), buttons, and shortcuts. |
| `tests/test_gui_card_reveal.py` | Tests single reveal path, flip animation progression, and zero reveals on rejected verdicts. |
| `tests/test_gui_clue_highlight.py` | Tests `Clue.region_cells` highlighting across binary/counting/fact clues and Boundary 4 grammar isolation. |
| `tests/test_gui_controls.py` | Tests Load, Restart, Hint, and Auto Solve buttons, keyboard shortcuts, and state resets. |
| `tests/test_gui_fx_animations.py` | Tests Phase 5 `fx.py` easing/math, midpoint flash seam & proof pulse, 120 ms reticle lock-on snap, 160 ms clue scan-in & 1.8 s breathing, refusal micro-feedback, 120 ms pixel-matrix clock, and 70 ms hover transitions. |
| `tests/test_gui_overlays_nav.py` | Tests Phase 6 `overlays.py` 180 ms wipe & stripe slide, all 4 modal kinds, Puzzle Solved manual/Auto Solve triggers, Load Picker 3×3↔4×4 switching, Confirm Exit/Restart guards, Arrow/WASD reticle-synced navigation, 60 FPS headless smoke loop, and Boundary 4 isolation. |
| `tests/test_gui_menu.py` | Tests `menu.py` Start Menu copy (`DEDUCTION SYSTEM // DPLL-SAT`), minimalist right-wing layout, `START`/`EXIT` click/press-release & keyboard navigation (`↑/↓`, `W/S`, `Enter`, `Space`, `Esc`), `2.4 s` strictly sequential boot choreography (Title L→R → Subheading → `START` → `EXIT` Top→Bottom) & once-per-launch `intro_seen` guard, menu-only looping BGM (`MenuMusicController`), `120 ms` reticle lock-on snap, `70 ms` hover blend, unified stationary button geometry (matching keyboard navigation without push-out shifts), `180 ms` click confirm pulse, `2.4 s` ambient schematic patrol, `120 ms` pixel loader, Graphic Realism pixel tokens, `GriductiveApp` input isolation & transitions, `main()` startup wiring, and Boundary 4 isolation. |
| `tests/test_gui_selector_pause_transitions.py` | Tests ADR-003 JSON puzzle discovery & zero-guess entailment solving, `PuzzleSelectorMenu` browsing/reticle/wireframe rendering, unified 3-phase `slide_curtain` (`Enter → Hold → Exit`) & async `is_ready` hold transitions, `PauseMenu` (`Continue`/`Puzzle Selector`/`Main Menu`) isolation & timer freeze, unified navigation transitions across Menu ↔ Selector ↔ Gameplay, and Boundary 4 isolation. |

---

## 3. Window Layout & Geometry

The application renders into a fixed `1100 × 760` window at `60 FPS` (`WINDOW_WIDTH`, `WINDOW_HEIGHT`, `FPS` in `theme.py`):

```text
+-----------------------------------------------------------------------------+
| Header Banner & ControlsBar                          Rect(0, 0, 1100, 74)   |
|  GRIDUCTIVE // SOLVER [■] NxN | [LOAD L] [RESTART R] [HINT H] [AUTO SOLVE A]|
|  > Telemetry / Hint Ticker Strip                     Rect(0, 52, 1100, 22)  |
+---------------------------------------------------+-------------------------+
| +  Workspace Frame (Rect(0, 74, 1100, 654))       | Side Panel Container  + |
|  BoardRenderer                                    | Rect(800, 88, 270, 628) |
|  Rect(40, 88, 740, 628)                           |  - Obsidian #101218     |
|                                                   |  - Telemetry Split-Rows |
|  - Column headers: A, B, C, ...                   |    (SOLVED/UNSOLVED/KB) |
|  - Row headers:    1, 2, 3, ...                   |  - Divider (y = 208)    |
|  - N x N Character Cards (name, profession,       |  - VerdictPanel         |
|    coord, status badge, clue / face-down box)     |    Rect(800,212,270,496)|
|                                                   |    * Dossier Inspector  |
|                                                   |    * [I] / [C] Bar      |
| +                                                 |    * Terminal Feedback+ |
+---------------------------------------------------+-------------------------+
| Bottom Utility Bar                                   Rect(0, 728, 1100, 32) |
|  [LMB] Select [ARROWS] Move [I] [C] [H] [A] [R] [Esc] Pause | DPLL//B4      |
+-----------------------------------------------------------------------------+
(Full-width ModalOverlay layer renders centered over Rect(0, 0, 1100, 760)
 when Puzzle Solved, Load Puzzle Picker, Pause Menu, Confirm Exit, or Confirm
 Restart is open. On game launch with `show_start_menu=True`, StartMenu renders
 full-viewport (`"menu"`), transitioning smoothly via `SceneTransition` into
 PuzzleSelectorMenu (`"selector"`) and then active gameplay (`"game"`).)
```

---

## 4. Module-by-Module Breakdown

### 4.1 `Source/griductive/gui/__init__.py`
Re-exports the public GUI API:
- `AvatarProfile`, `AvatarRenderer`, `FallbackStrategy`, `Gender`, `GenderPredictor`
- `BoardRenderer`
- `ControlsBar`
- `DEFAULT_TRANSITION_CONFIG`, `SceneTransition`, `TransitionConfig`, `TransitionDirection`, `TransitionFrame`, `TransitionPhase`, `TransitionStyle`
- `GriductiveApp`, `ScreenMode`
- `MENU_MUSIC_PATH`, `MenuAction`, `MenuMusicController`, `StartMenu`
- `ModalOverlay`, `OverlayKind`, `PuzzleOption`, `SolvedStats`
- `PuzzleSelectorMenu`, `SelectorAction`
- `VerdictFeedback`, `VerdictPanel`
- `clear_avatar_cache`, `draw_avatar`, `format_clue_text`, `generate_avatar_profile`, `launch_gui`, `predict_gender`, `render_avatar_surface`

### 4.2 `Source/griductive/gui/app.py`
Main orchestrator owning the Pygame window, event loop, scene transitions, and sub-components.

- **Type `ScreenMode = Literal["menu", "selector", "game"]`**
- **Class `GriductiveApp(state=None, engine=None, agent=None, puzzles=None, active_puzzle_id=None, on_select_puzzle=None, show_start_menu=False, transition_config=None, menu_music=None)`**
  - **Sub-components & Layout Rects:** `start_menu` (`StartMenu`), `menu_music` (`MenuMusicController`), `puzzle_selector` (`PuzzleSelectorMenu`), `scene_transition` (`SceneTransition`), `board_renderer` (`BoardRenderer`), `verdict_panel` (`VerdictPanel`), `controls_bar` (`ControlsBar`), `overlay` (`ModalOverlay`), `workspace_rect`, `side_panel_rect`, `telemetry_row_rects` (`SOLVED`, `UNSOLVED`, `CLUES` 65%/35% split-row rects), `bottom_bar_rect`.
  - **State attributes:**
    - `screen_mode: ScreenMode` (`"menu"` when `show_start_menu=True`, else `"game"`), properties `is_in_menu`, `is_in_selector`, `is_transitioning`
    - `state: PublicState | None`, `_initial_state: PublicState | None`
    - `selected_cell: Cell | None`, `selected_clue: Clue | None`, `highlight_cells: set[str]`, `hinted_cell: Cell | None`
    - `hint_message: str | None`, `is_auto_solving: bool`, `is_running: bool`
    - `puzzle_options: tuple[PuzzleOption, ...]`, `active_puzzle_id: str | None`, `_session_steps`, `_session_elapsed_s`, `_solved_banner_shown`
  - **State & Interaction Methods:**
    - `start_game(option=None, *, animate=False)` — transitions into `"game"` (optionally loading `option`), resets session timer, completes menu animations, displays contextual `GRIDUCTIVE // SECTOR DEPLOYMENT` transfer curtain when animating, and triggers `board_renderer.trigger_intro_cascade()`.
    - `open_puzzle_selector(*, animate=False)` — stops Auto Solve, closes overlays, syncs `puzzle_selector`, and transitions to `"selector"`.
    - `open_start_menu(*, animate=False)` — stops Auto Solve, closes overlays, resets `start_menu`, and transitions to `"menu"`.
    - `open_pause_menu()` — stops Auto Solve and opens `ModalOverlay` in `"pause_menu"` mode (`Continue`, `Puzzle Selector`, `Main Menu`).
    - `set_state(state)` — updates displayed `PublicState` and captures initial baseline if unset.
    - `set_puzzles(puzzles, active_puzzle_id=None)` — registers selectable archive entries for both `PuzzleSelectorMenu` and the Load Picker overlay.
    - `select_cell(cell)` — selects a card, syncs `verdict_panel`, and sets `highlight_cells` to `set(clue.region_cells)` if revealed or `{cell}` otherwise.
    - `move_selection(d_row, d_col) -> Cell | None` — moves selection across the $N \times N$ board (clamping at borders, defaulting to `'A1'` if none selected), synced with the animated `120 ms` selection reticle.
    - `select_clue(clue)` — directly selects a revealed `Clue` and highlights `clue.region_cells`.
    - `submit_verdict(cell, status) -> VerdictResult | None` — calls `engine.submit_verdict(cell, status)`, refreshes `PublicState`, triggers `board_renderer.trigger_card_flip()` for newly revealed cells (plus synchronized proof pulse) and immediately refreshes `selected_clue` / `highlight_cells` for the selected newly revealed cell (or triggers `board_renderer.trigger_cell_refusal()` on `NOT_PROVABLE` / `CONTRADICTED`), updates `verdict_panel` feedback, and opens the `PUZZLE SOLVED` overlay when the final unsolved card is proved.
    - `on_auto_solve_step(step, new_state)` — callback handler for Auto Solve; diffs `new_state.revealed` to trigger flip animations, focuses the proved cell, and triggers the `PUZZLE SOLVED` overlay when `new_state.unsolved` becomes empty.
    - `open_load_picker()`, `open_confirm_exit()`, `open_confirm_restart()`, `dismiss_overlay()` — modal overlay lifecycle helpers.
    - `select_puzzle_option(option, *, animate=False)` / `load_next_puzzle(*, animate=True)` — switches puzzles from the archive picker or victory banner and resets session state (triggering the board entrance cascade when `animate=True`).
    - `load_puzzle(puzzle_source=None, *, animate=False)` — stops Auto Solve, loads a new `PublicState` (or delegates to `engine.load_puzzle` / `engine.load`), closes overlays, and resets selections, highlights, feedback, telemetry counters, and gameplay animations via `finish_animations(include_transition=False)` (preserving any active scene transition's Hold → Exit lifecycle; triggers board entrance cascade when `animate=True`).
    - `restart(*, animate=False)` — stops Auto Solve, resets engine or restores `_initial_state`, closes overlays, and clears all UI traces, session stats, and gameplay animations via `finish_animations(include_transition=False)` (triggers board entrance cascade when `animate=True`).
    - `request_hint()` — queries `agent.hint(state)` (supports tuple, dataclass with `outcome`/`cell`/`forced_cell`, or dict), highlights the forced cell without modifying game state, and sets `hint_message`.
    - `step_auto_solve() -> bool` — advances one solver step via `solver.step(...)`.
    - `start_auto_solve()` / `stop_auto_solve()` — spawns a daemon `threading.Thread` invoking `solver.solve(state, on_step=...)` (falls back to `step_auto_solve()` if only `step` exists).
    - `handle_key_event(key, mod=0)` / `handle_click_event(pos)` — unified event routers suppressing input mid-transition (`scene_transition.is_active`), enforcing Start Menu & Puzzle Selector isolation, modal input isolation, Arrow/WASD navigation, top controls, board selection, and verdict submission.
    - `update_animations(dt=1/FPS, mouse_pos=None)` / `finish_animations(*, include_transition=True)` — deterministically advances or completes active animations across `scene_transition` (when `include_transition=True`), `start_menu`, `puzzle_selector`, `controls_bar`, `verdict_panel`, `board_renderer`, and `overlay` (pausing session elapsed timer outside active gameplay).
  - **Rendering & Loop:**
    - `render_frame(dt=None)`, `_render_active_scene(surface, mouse_pos)`, `_build_board_meta()`, `_build_telemetry_row_rects()`, `_render_header(...)`, `_render_side_panel(...)`, `_render_bottom_bar(...)`, `_render_empty_state(...)`
    - `run(max_frames=None)` — processes `QUIT`, `KEYDOWN`, and left-click `MOUSEBUTTONDOWN` / `MOUSEBUTTONUP` events (with tactile `MOUSEBUTTONDOWN` press recoil + `MOUSEBUTTONUP` release activation on the Start Menu and Puzzle Selector) through `handle_key_event` / `handle_click_event`, passes clamped frame `dt` to `render_frame(dt=...)`, and ticks `FPS`.
- **Helper `launch_gui(state=None, engine=None, agent=None, puzzles=None, active_puzzle_id=None, on_select_puzzle=None, show_start_menu=True, transition_config=None)`** — instantiates `GriductiveApp` (defaulting to the Start Menu) and calls `run()`.

### 4.3 `Source/griductive/gui/board.py`
Renders the $N \times N$ board, axes, cards, highlights, and flip animations purely from `PublicState`.

- **Class `BoardRenderer(rect=None, *, avatar_renderer=None, avatar_seed=None)`**
  - **Layout & Hit-testing:**
    - `calculate_layout(n)` — computes `pygame.Rect` for every cell (`A1`..`<Col><Row>`) within `self.bounds`, accounting for `GRID_HEADER_SIZE` and `CARD_PADDING`.
    - `cell_at(pos) -> Cell | None` — returns the cell under screen coordinates `pos`.
    - `get_cell_rect(cell) -> pygame.Rect | None` — returns the cached rect for a cell.
  - **60 FPS Mechanical-Optical Animations (`DESIGN.md` §6):**
    - `trigger_card_flip(cell)` — initiates the `260 ms` card flip (`flip_scale` horizontal squeeze + 2-frame `3px` Acid Lime / stark white optical flash seam at midpoint `0.5`) and synchronized `200 ms` expanding `1px` Signal Mint proof pulse (`0 → 6px`).
    - `trigger_proof_pulse(cell)` / `is_proof_pulsing(cell) -> bool` — triggers or queries the `200 ms` Signal Mint proof pulse ring.
    - `trigger_cell_refusal(cell, verdict)` / `is_cell_refusal_animating(cell) -> bool` — triggers `220 ms` Hazard Amber border pulse (`NOT_PROVABLE`, no shake) or `140 ms` Signal Crimson card border flash (`CONTRADICTED`).
    - `is_card_flipping(cell) -> bool` — checks whether a cell is currently flipping.
    - `is_reticle_snapping() -> bool` / `get_reticle_state() -> tuple[Rect | None, int, float]` — tracks `120 ms` `ease_out_expo` reticle lock-on snap with `+6px → +2px` inward padding contraction (locks immediately on initial selection from `None`).
    - `clue_scan_progress` / `is_clue_scanning() -> bool` / `clue_border_alpha() -> int` — tracks `160 ms` top-to-bottom Electric Cyan scanline sweep on `Clue.region_cells` entry followed by a `1.8 s` sinusoidal border breathing loop (`185..255`).
    - `intro_progress` / `is_intro_animating() -> bool` / `trigger_intro_cascade()` — controls the `450 ms` tactical diagonal wave cascade entrance (`card_cascade_window`, `-18px → 0px` drop + alpha fade `0 → 255`), optical Electric Cyan scanline sweep, and reticle lock-on snap across $N \times N$ cards.
    - `update_animations(step=None, dt=None)` — deterministically advances all active board animations (supports legacy normalized flip `step` or `dt` in seconds, defaulting to `1.0 / FPS`).
    - `finish_animations()` — immediately completes/clears all active board animations (settling `_intro_progress = 1.0`).
  - **Static Inspection Helpers:**
    - `is_cell_revealed(cell, state) -> bool`
    - `get_revealed_clue(cell, state) -> Clue | None`
  - **Rendering:**
    - `render(surface, state, highlight_cells=None, selected_cell=None, hint_cell=None, clue_source_cell=None, advance_animations=True, dt=None)` — recalculates layout, draws tracked axes, cards, refusal overlays, expanding proof pulses, and the animated stark white `draw_reticle()`, then optionally ticks `update_animations(dt=dt)`.
    - `_render_headers(surface, n, selected_cell=None)` — draws tracked `JetBrains Mono` column letters (`A..`) and row numbers (`1..N`) with centered `4px` axis ticks; highlights the active column/row matching `selected_cell` in chalk white with an Acid Lime tick.
    - `_render_card(...)` — responsive typography and procedural portrait sizing (`56×56` on 3×3, `42×42` on 4×4, `30×30` on 5×5) across grids:
      - *Face-Down (`UNSOLVED`):* matte `#151820` body, coordinate + `[?]` top strip, framed procedural geometric portrait (derived solely from public `CellInfo.name`) beside vertically centered character name & uppercase profession, recessed `#101218` `[ CLASSIFIED ]` slot with centered subtle `+` crosshair watermark (zero hidden-status leaks).
      - *Face-Up (`REVEALED`):* solid top semantic header band (Signal Mint `INNOCENT` with procedural checkmark or Signal Crimson `CRIMINAL` with procedural cross), semantic-bordered procedural portrait beside name & uppercase profession separated by `1px` hairline, recessed `#101218` clue box rendering `wrap_clue_lines(format_clue_text(clue), ...)` with Electric Cyan operator emphasis and a `4×4 px` Acid Lime source pip when active.
      - *Overlays:* Electric Cyan `2px` perimeter + translucent wash + corner targeting dots on `Clue.region_cells`; Acid Lime `2px` outline + `FORCED` micro-tag on `hint_cell`.

### 4.4 `Source/griductive/gui/verdict_panel.py`
Renders the Selected Dossier Inspector, adjacent dual verdict action bar, and structured terminal feedback log inside the right Obsidian Inspector panel (`DESIGN.md` §5.3).

- **Dataclass `VerdictFeedback` (frozen)**
  - Fields: `cell`, `character_name`, `status`, `verdict`.
  - Computed properties: `title`, `header_prefix`, `header_label`, `badge_icon`, `state_note`, `message`, `explanation`, `color_border`, `color_bg`, `header_ink`.
  - Distinct semantics:
    - `ACCEPTED` → Signal Mint (`[✓] VERDICT ACCEPTED` / `[PROVEN]` / `CARD REVEALED`)
    - `NOT_PROVABLE` → Hazard Amber + diagonal amber hatch accent (`[!] REFUSAL: NOT PROVABLE` / `[SPECULATIVE]` / `STATE UNCHANGED`)
    - `CONTRADICTED` → Signal Crimson (`[✕] REFUSAL: CONTRADICTED` / `[CONTRADICTION]` / `STATE UNCHANGED`)
- **Class `VerdictPanel(bounds, *, avatar_renderer=None, avatar_seed=None)`**
  - Layout rects: `dossier_rect`, `btn_innocent_rect`, `btn_criminal_rect` (`44px` tall, `4px` center gap, enabled only when `selected_cell` is in `state.unsolved` and not in `state.proved`), `feedback_rect`, `feedback_header_rect` (`22px` solid status header).
  - Visual structure:
    - *Selected Dossier Inspector:* Electric Cyan `TARGET // CELL <COORD>` eyebrow, `Playfair Display` `24px` editorial serif character name, tracked uppercase `JetBrains Mono` profession, top-right `62×62 px` framed procedural dossier portrait (derived solely from public character name), and public status pill (`UNSOLVED`, `INNOCENT`, `CRIMINAL` — Boundary 4).
    - *Adjacent Dual Verdict Action Bar:* `[I] INNOCENT` (Signal Mint) and `[C] CRIMINAL` (Signal Crimson) buttons with embedded inverted keycaps, dark-tinted rest fills, solid color inversion on hover, and muted disabled styling for proved/unselected states.
    - *Structured `VerdictFeedback` Terminal Card:* Solid `22px` colored status header (with diagonal amber hatch accent & `5px` hazard stripe rail for `NOT_PROVABLE`), pitch-black `#0D0E12` monospace explanation body, and tinted semantic badge footer.
  - Methods: `set_selected_cell(cell)`, `set_feedback(feedback)`, `create_feedback(cell, character_name, status, result)`, `handle_click(pos, is_unsolved)`, `handle_key(key, is_unsolved)`, `update_animations(dt=1/FPS, mouse_pos=None, can_submit=None)`, `finish_animations()`, `is_feedback_animating()`, `feedback_shake_offset()`, `feedback_border_alpha()`, `hover_progress(key)`, `render(surface, state, mouse_pos)`.
  - Micro-animations (`DESIGN.md` §6): `220 ms` Hazard Amber border pulse (`255 → 140 → 255`, zero shake) on `NOT_PROVABLE`; `240 ms` damped horizontal micro-shake (`sin(t * 6π) * 5 * (1 - t)`) on `CONTRADICTED`; `70 ms` crisp hover transitions on `[I] INNOCENT` and `[C] CRIMINAL` (instant snap when rendered without `update_animations()`).
  - Private render helpers: `_render_selected_details`, `_render_status_row`, `_render_action_buttons`, `_draw_verdict_button`, `_render_feedback_box`, `_render_feedback_header_label`, `_render_wrapped_text`.

### 4.5 `Source/griductive/gui/controls.py`
Renders and dispatches the Graphic Realism top `74px` HUD header, four mandatory controls, and lower `22px` telemetry ticker strip.

- **Class `ControlsBar(bounds)`**
  - Regions: `main_bar_rect` (upper `52px` obsidian bar) and `ticker_rect` (lower `22px` monochrome ticker strip).
  - Left identity cluster: `GRIDUCTIVE` (`Barlow Condensed ExtraBold`) + `// SOLVER` (`JetBrains Mono`), `6×6 px` Acid Lime status pip, and compact board/KB metadata pill.
  - Right action button rects (`34px` height, `8px` spacing, `2px` radius, integrated keycap badges):
    - `btn_load_rect` (`94px`) & `btn_restart_rect` (`116px`) — dark slate with chalk-white border & keycap inversion on hover (`70 ms` transition when driven).
    - `btn_hint_rect` (`92px`) — Electric Cyan tactical outlined button inverting solid cyan on hover (`70 ms` transition when driven).
    - `btn_autosolve_rect` (`152px`) — hero solid Acid Lime `#C8FF00` CTA with dark ink; flips to obsidian fill with quantized pulsing Lime border, inline `7×7` `draw_pixel_loader()`, and `SOLVING...` driven by a deterministic `120 ms` step clock when active.
  - Animation API: `loader_phase` property, `hover_progress(key)`, `update_animations(dt=1/FPS, mouse_pos=None, is_solving=False)`, `finish_animations()`.
  - `handle_click(pos) -> str | None` — returns `'load'`, `'restart'`, `'hint'`, `'auto_solve'`, or `None`.
  - `handle_key(key) -> str | None` — maps keyboard shortcuts to the same action strings.
  - `render(surface, mouse_pos, is_solving=False, status_message=None, board_meta=None, loader_phase=None)` — renders header, identity cluster, four controls, and ticker strip (`> ...`).

### 4.6 `Source/griductive/gui/clue_view.py`
- **`format_clue_text(clue: Clue) -> list[str]`**
  - Converts a `Clue` into concise lines for card display:
    - `fact`: `["FACT:", "<cell> is <STATUS>"]`
    - `same`: `["SAME STATUS:", "<c1> & <c2>"]`
    - `different`: `["DIFFERENT:", "<c1> != <c2>"]`
    - `exactly` / `at_least` / `at_most`: `["<OP> <k>", "in <len> cells"]`
    - Bonus/extension kinds (ADR-004): uppercased kind header + up to 2 `key=value` entries from `clue.payload`.
- **`is_operator_line(line: str, line_index: int) -> bool`** — flags clue operator header lines for Electric Cyan emphasis.
- **`wrap_clue_lines(lines, font, max_width, max_lines=4) -> list[tuple[str, bool]]`** — word-wraps formatted clue lines with ellipsis clamping for 3×3, 4×4, and 5×5 cards.

### 4.7 `Source/griductive/gui/theme.py`
Defines all Graphic Realism visual tokens, geometry constants, and bundled typography loading:
- **Window:** `WINDOW_WIDTH=1100`, `WINDOW_HEIGHT=760`, `WINDOW_TITLE`, `FPS=60`.
- **Palette (Graphic Realism — `DESIGN.md` §2):** Matte obsidian/graphite neutrals (`COLOR_BG` `#0B0C0E`, `COLOR_HEADER_BG` `#0F1115`, `COLOR_FOOTER_BG` `#0D0E12`, `COLOR_SURFACE` `#12141A`, `COLOR_SURFACE_INSPECTOR` `#101218`, `COLOR_SURFACE_ELEVATED` `#1A1D25`, `COLOR_SURFACE_BORDER` `#262A34`, `COLOR_BORDER_STRONG` `#3F4554`, `COLOR_GRID_CROSSHAIR` `#222630`, `COLOR_STRIPE_BASE` / `COLOR_STRIPE_ALT`), high-contrast chalk/silver inks (`COLOR_TEXT_PRIMARY` `#ECEEF2`, `COLOR_TEXT_SECONDARY` `#A7AEBD`, `COLOR_TEXT_MUTED` `#636A7B`, `COLOR_INK_DARK`, `COLOR_INVERT_BG`, `COLOR_VALUE_CHIP_BG` `#B8BDC7`), signature **Acid Lime** (`COLOR_ACCENT_LIME` `#C8FF00`, `COLOR_ACCENT_LIME_HOVER`, `COLOR_ACCENT_LIME_BG`), **Electric Cyan** (`COLOR_ACCENT_CYAN` `#38BDF8`, `COLOR_ACCENT_CYAN_BG`), reticle tokens (`COLOR_RETICLE`, `COLOR_RETICLE_HALO`), and legacy aliases (`COLOR_CARD_BORDER`, `COLOR_TEXT_ACCENT`).
- **Semantic Status & Feedback:** Signal Mint (`COLOR_STATUS_INNOCENT*`, `COLOR_VERDICT_ACCEPTED*`), Signal Crimson (`COLOR_STATUS_CRIMINAL*`, `COLOR_REFUSAL_CONTRADICTED*`), Hazard Amber (`COLOR_REFUSAL_NOT_PROVABLE*`), and Tactical Slate (`COLOR_STATUS_UNSOLVED*`).
- **Buttons:** `COLOR_BTN_INNOCENT*`, `COLOR_BTN_CRIMINAL*`, `COLOR_BTN_DISABLED*`, `COLOR_BTN_CONTROL*`.
- **Highlights:** `COLOR_HIGHLIGHT_BORDER` (Electric Cyan `#38BDF8`), `COLOR_HIGHLIGHT_FILL` (semi-transparent RGBA cyan wash `(56, 189, 248, 34)`), `COLOR_HINT_BORDER` (Acid Lime `#C8FF00`).
- **Procedural Character Avatars (`DESIGN.md` §2.5):** `COLOR_AVATAR_BG` (`#0E1117`), `COLOR_AVATAR_HALO` (`#1D222E`), `COLOR_AVATAR_FRAME`, `COLOR_AVATAR_SPECULAR`, plus curated palettes `AVATAR_SKIN_PALETTE`, `AVATAR_HAIR_PALETTE`, `AVATAR_SHIRT_PALETTE_MALE`, `AVATAR_SHIRT_PALETTE_FEMALE`, `AVATAR_SHIRT_PALETTE_NEUTRAL`, and `AVATAR_SHIRT_ACCENT_PALETTE`.
- **Layout:** `HEADER_HEIGHT=74`, `HEADER_TICKER_HEIGHT=22`, `BOTTOM_BAR_HEIGHT=32`, `INSPECTOR_PANEL_WIDTH=270`, `GRID_TOP_MARGIN=100`, `GRID_LEFT_MARGIN=60`, `GRID_HEADER_SIZE=32`, `CARD_PADDING=8`, `CARD_CORNER_RADIUS=2`, `CONTROL_CORNER_RADIUS=2`.
- **Typography Loader:** `FONTS_DIR`, `FONT_FILES` (mapping 11 role keys: `wordmark`, `wordmark_bold`, `display`, `display_semibold`, `serif`, `serif_medium`, `ui`, `ui_bold`, `mono`, `mono_medium`, `mono_bold`), `load_font(role, size)` (cached by `(filename, size)` with automatic `pygame.font.SysFont` fallback and `pygame.register_quit` handle cleanup), and `clear_font_cache()`.

### 4.8 `Source/griductive/gui/primitives.py`
Procedural Graphic Realism Pygame drawing helpers (zero external bitmap sprites):
- `draw_crosshair(surface, center, size=12, color=..., thickness=1)` — single `+` registration mark.
- `draw_crosshairs(surface, rect, inset=14, size=12, color=..., thickness=1, center_mark=False)` — four corner `+` registration crosshairs (and optional centered watermark for unsolved cards).
- `draw_reticle(surface, rect, arm=10, thickness=2, padding=2, color=..., halo_color=...)` — stark white 4-corner L-bracket selection reticle (`┌ ┐ / └ ┘`) with `1px` dark outer halo.
- `draw_keycap(surface, pos, label, ...)` — compact inverted keycap hint pills (`[L]`, `[R]`, `[H]`, `[A]`, `[I]`, `[C]`, `[LMB]`, `[Esc]`), returning the drawn `pygame.Rect`.
- `draw_diagonal_stripes(surface, rect, stripe_color=..., bg_color=..., stride=16, stripe_width=6, offset=0)` — clipped `45°` matte diagonal stripes preserving the surface's previous clip rect.
- `draw_pixel_loader(surface, pos, phase=0, grid_size=7, pixel_size=3, gap=1, ...)` — procedural `7×7` pixel-matrix activity emblem with deterministic Acid Lime orbital heartbeat.

### 4.9 `Source/griductive/gui/fx.py`
Deterministic 60 FPS mechanical-optical animation math and timing budgets (`DESIGN.md` §6):
- **Timing Constants (seconds):** `FLIP_DURATION_S=0.260`, `PROOF_PULSE_DURATION_S=0.200`, `RETICLE_SNAP_DURATION_S=0.120`, `CLUE_SCAN_DURATION_S=0.160`, `CLUE_BREATHE_PERIOD_S=1.800`, `REFUSAL_NOT_PROVABLE_DURATION_S=0.220`, `REFUSAL_CONTRADICTED_DURATION_S=0.240`, `REFUSAL_CARD_FLASH_DURATION_S=0.140`, `AUTO_SOLVE_TICK_S=0.120`, `HOVER_DURATION_S=0.070`, `MODAL_WIPE_DURATION_S=0.180`, `MENU_INTRO_DURATION_S=2.400`, `SELECTOR_INTRO_DURATION_S=0.450`, `BOARD_INTRO_DURATION_S=0.450`, `BUTTON_PRESS_PULSE_DURATION_S=0.180`, `BUTTON_SHEEN_DURATION_S=0.280`, `MENU_MATRIX_CYCLE_S=2.400`, `TRANSITION_ENTER_DURATION_S=0.180`, `TRANSITION_HOLD_DURATION_S=0.090`, `TRANSITION_EXIT_DURATION_S=0.180`.
- **Easing & Quantization:** `clamp01(t)`, `sub_progress(t, start, end)`, `card_cascade_window(row, col, n)`, `ease_out_expo(t)`, `ease_out_cubic(t)`, `ease_in_out_cubic(t)`, `quantized_step(t, steps)`.
- **Interpolation & Motion:** `lerp(a, b, t)`, `lerp_color(c1, c2, t)`, `lerp_rect(r1, r2, t)`, `step_towards(current, target, max_delta)`.
- **Effect Curves:** `flip_scale(t)`, `is_flip_flash_frame(t)`, `damped_shake_offset(t)`, `amber_pulse_alpha(t)`, `breathing_alpha(elapsed_s)`.

### 4.10 `Source/griductive/gui/menu.py`
Full-viewport Graphic Realism Start Menu rendered on game launch (`DESIGN.md` §5.5, §6):
- **Types & Constants:** `MenuAction = Literal["start", "exit"]`, `EYEBROW_TEXT = "DEDUCTION SYSTEM // DPLL-SAT"`.
- **Class `StartMenu(viewport, *, skip_intro=False)`**
  - **Layout Rects:** `top_bar_rect` (`48px` obsidian status strip with breathing Acid Lime pip + `7×7` pixel-matrix loader), `bottom_bar_rect` (`32px` shortcut footer), `left_stage_rect` (`700px` Swiss-poster wordmark, Editorial Serif subtitle, command block), `right_wing_rect` (`400px` `45°` diagonal matte stripes), `dossier_card_rect` (spacious minimalist Obsidian focal card), `schematic_rect` (minimalist 3×3 logic matrix aligned flush to the card's `28px` Swiss-grid column — purely decorative, zero puzzle state leaked), `btn_start_rect` (`01 | START [Enter]`), `btn_exit_rect` (`02 | EXIT [Esc]`, unified keyboard-style stationary alignment without push-out shift).
  - **Properties & Animation API:** `selected_index`, `selected_action`, `intro_progress`, `intro_seen` (per-launch in-memory guard ensuring the opening intro runs strictly once per app session), `title_reveal_progress`, `subheading_reveal_progress`, `buttons_reveal_progress`, `start_button_reveal_progress`, `exit_button_reveal_progress`, `loader_phase`, `pressed_action`, `click_pulse_progress`, `matrix_patrol_index`, `is_animating()`, `is_reticle_snapping()`, `hover_progress(key)`, `sheen_progress(key)`, `current_stripe_offset()`, `get_reticle_state()`, `mark_intro_seen()`, `trigger_click_feedback(action)`, `reset(replay_intro=False)`, `select_index(index)`, `update_animations(dt=1/FPS, mouse_pos=None)`, `finish_animations()`.
  - **Input & Render API:** `handle_mouse_down(pos) -> MenuAction | None`, `handle_mouse_up(pos) -> MenuAction | None`, `handle_click(pos) -> MenuAction | None`, `handle_key(key) -> MenuAction | None`, `render(surface, mouse_pos=(0, 0), puzzle_count=0, active_grid_size=None)`.

### 4.11 `Source/griductive/gui/puzzle_selector.py`
Full-viewport Graphic Realism Puzzle Selector shown after `START` on the Main Menu (`DESIGN.md` §5.6):
- **Type:** `SelectorAction = Literal["deploy", "back", "select_option"]`
- **Class `PuzzleSelectorMenu(viewport, options=(), active_puzzle_id=None, *, skip_intro=False)`**
  - **Layout Rects:** `top_bar_rect` (`48px` header with sector count & `7×7` pixel loader), `bottom_bar_rect` (`32px` shortcut footer), `left_stage_rect` (`700px` scrollable archive rows + `DEPLOY [Enter]` / `BACK [Esc]`), `right_wing_rect` (`400px` `45°` diagonal matte stripes), `dossier_card_rect` (floating Obsidian telemetry card), `schematic_rect` (dynamic `N×N` neutral wireframe preview — strict Boundary 4), `row_rects`, `btn_deploy_rect`, `btn_back_rect`.
  - **Animation Suite:** Once-per-launch staggered cascade entrance over `450 ms` (eyebrow & headline slide `-24px -> 0px` with alpha fade, expanding Electric Cyan hairline `0 -> 42px`, per-row cascade `-32px -> 0px` with alpha fade and hidden rows waiting until their cascade window, bottom action buttons DEPLOY/BACK slide `+24px -> 0px` with alpha fade, right-wing Obsidian Dossier slide `+36px -> 0px` with alpha fade; skipped on subsequent visits in the same session), `120 ms` 4-corner reticle lock-on snap, `160 ms` optical cyan scanline sweep across wireframe + `120 ms` telemetry flash upon switching sectors, `70 ms` per-row hover blends, pointer press recoil with tightened reticle, `180 ms` expanding confirm pulse on DEPLOY/BACK, `1.8 s` breathing status pips, and `3.0 s` ambient wireframe radar sweep.
  - **API:** `options`, `selected_index`, `selected_option`, `intro_progress`, `intro_seen`, `mark_intro_seen()`, `schematic_scan_progress`, `telemetry_flash_progress`, `click_pulse_progress`, `pressed_action`, `is_animating()`, `is_reticle_snapping()`, `hover_progress(key)`, `row_hover_progress(index)`, `current_stripe_offset()`, `get_reticle_state()`, `trigger_click_feedback(target)`, `set_options()`, `reset(*, replay_intro=False)`, `select_index()`, `update_animations()`, `finish_animations()`, `handle_mouse_down()`, `handle_mouse_up()`, `handle_click()`, `handle_key()`, `render()`.

### 4.12 `Source/griductive/gui/transitions.py`
Unified 60 FPS 3-phase full-screen scene transition engine shared identically across Menu ↔ Puzzle Selector ↔ Gameplay (`DESIGN.md` §6.2 #10):
- **Types & Presets:** `TransitionPhase = Literal["idle", "enter", "hold", "exit"]`, `TransitionDirection = Literal["left_to_right", "right_to_left"]`, `TransitionStyle = Literal["slide_curtain", "none"]`, `TransitionFrame(phase, phase_progress, progress, offset_x, loader_phase)`, `TransitionConfig(style, enter_duration_s, hold_duration_s, exit_duration_s, direction, accent_color, title, subtitle)` (with computed `duration_s`), `DEFAULT_TRANSITION_CONFIG` (`slide_curtain`: `180 ms` Enter + `90 ms` Hold + `180 ms` Exit = `450 ms`), and extensible `TRANSITION_RENDERERS` registry.
- **Class `SceneTransition(default_config=DEFAULT_TRANSITION_CONFIG)`**
  - **API:** `is_active`, `phase`, `phase_progress`, `progress`, `load_completed`, `midpoint_fired`, `has_snapshot`, `loader_phase`, `config`, `curtain_offset_x(viewport_width)`, `start(from_snapshot, on_load, *, is_ready=None, config=None)`, `update(dt)`, `finish()`, `render(surface)`.
  - **3-Step Sequence:** (1) **Enter:** full-screen matte obsidian panel with `3px` Acid Lime edge rails, corner crosshairs, and centered `GRIDUCTIVE // TRANSFER` + `7×7` pixel-matrix emblem slides in (`ease_out_cubic`) until `offset_x == 0`; (2) **Hold:** stays locked at `100%` viewport coverage while `on_load()` initializes the target scene (and optional `is_ready()` resolves); (3) **Exit:** continues sliding off-screen in the same direction (`ease_in_out_cubic`) to reveal the newly loaded live scene.

### 4.13 `Source/griductive/gui/overlays.py`
Full-width Marathon-style modal banner overlays with `180 ms` vertical unfold wipe and `16px` diagonal stripe slide (`DESIGN.md` §5.4, §6.2 #9):
- **Types & Helpers:**
  - `OverlayKind = Literal["puzzle_solved", "load_picker", "pause_menu", "confirm_exit", "confirm_restart"]`
  - `PuzzleOption(puzzle_id, title, size, source, subtitle="")` — frozen archive row descriptor.
  - `SolvedStats(board_size, total_cells, steps, elapsed_s, clues_revealed, mode="MANUAL")` — frozen victory telemetry.
  - `format_duration(elapsed_s) -> str` — `MM:SS` monospace formatter.
- **Class `ModalOverlay(viewport)`**
  - **Layout Rects:** `band_rect` (`220px` standard / `276px` for `pause_menu` / `292px` for `load_picker`), `stripe_wing_rect` (right third `45°` matte diagonal stripes), `btn_primary_rect`, `btn_secondary_rect`, `option_rects` (up to 4 visible archive rows), `pause_rects` + `btn_pause_continue_rect` / `btn_pause_selector_rect` / `btn_pause_menu_rect`.
  - **Lifecycle & Animation API:** `active_kind`, `is_open`, `wipe_progress`, `pause_selected_index`, `pause_selected_action`, `is_animating()`, `current_band_rect()`, `current_stripe_offset()`, `hover_progress(key)`, `open_solved(stats)`, `open_load_picker(options, active_puzzle_id=None)`, `open_pause_menu()`, `open_confirm_exit()`, `open_confirm_restart()`, `close()`, `update_animations(dt=1/FPS, mouse_pos=None)`, `finish_animations()`.
  - **Input & Render API:** `handle_click(pos) -> str | None`, `handle_key(key) -> str | None`, `render(surface, mouse_pos=(0, 0))`.

### 4.14 `Source/griductive/gui/avatar.py`
Reusable gender-aware procedural character avatar generator and cached Pygame geometric renderer (`docs/avatar-system.md`):
- **Types & Pools:** `Gender = Literal["male", "female", "neutral"]`, `FallbackStrategy = Literal["neutral", "male", "female", "seeded"]`, `HAIR_STYLES_BY_GENDER` (15 styles), `SHIRT_STYLES_BY_GENDER` (9 cuts), `SHIRT_PALETTES_BY_GENDER` (theme-tokenized).
- **Dataclass `AvatarProfile` (frozen):** `name`, `gender`, `hair_style`, `hair_color`, `skin_color`, `shirt_style`, `shirt_color`, `shirt_accent`, `seed`.
- **Class `GenderPredictor(fallback="neutral", treat_mostly_as_binary=True, country=None, detector=None, max_cache_size=512)`:** Lazily wraps a shared `gender-guesser` `Detector(case_sensitive=False)` with `extract_first_name()` normalization (titles, hyphenated/multi-word names), bounded LRU prediction caching, configurable fallbacks, and graceful degradation if `gender-guesser` is unavailable.
- **Class `AvatarRenderer(predictor=None, max_cache_size=256, supersample=2)`:** Draws minimalist, faceless geometric user icons (circular medallion + circular head + flat hair silhouette + domed shoulders clipped to the medallion with a 1-shape neckline cue; zero external images) on a `2×` supersampled alpha surface with `smoothscale` anti-aliasing, native-resolution `1px` Graphic Realism frame, and bounded LRU surface cache (`render_profile()`, `render_name()`, `draw()`, `clear_cache()`).
- **Convenience Helpers:** `extract_first_name()`, `derive_seed()`, `predict_gender()`, `generate_avatar_profile()`, `render_avatar_surface()`, `draw_avatar()`, `clear_avatar_cache()` (auto-cleared on `pygame.quit()`).

### 4.15 `Source/griductive/gui/assets/fonts/`
Static `.ttf` font assets bundled for the Graphic Realism visual design system (`DESIGN.md`, Section 3.2) and loaded through `theme.load_font()`:
- **Tech Display:** `Oxanium-SemiBold.ttf`, `Oxanium-Bold.ttf`
- **Condensed Wordmark:** `BarlowCondensed-Bold.ttf`, `BarlowCondensed-ExtraBold.ttf`
- **Editorial Serif:** `PlayfairDisplay-Medium.ttf`, `PlayfairDisplay-SemiBold.ttf`
- **UI Geometric Sans:** `SpaceGrotesk-Medium.ttf`, `SpaceGrotesk-Bold.ttf`
- **Technical Monospace:** `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Medium.ttf`, `JetBrainsMono-Bold.ttf`

### 4.16 `Source/griductive/gui/audio/`
Menu background music subpackage (`Source/griductive/gui/audio/__init__.py`) and bundled track (`Source/griductive/gui/audio/music/Everything Is Here It Can Be Said That Nothing Is Here Too.mp3`):
- **Constants:** `AUDIO_DIR`, `MENU_MUSIC_FILENAME = "Everything Is Here It Can Be Said That Nothing Is Here Too.mp3"`, `MENU_MUSIC_PATH`, `DEFAULT_MENU_MUSIC_VOLUME = 0.40`, `DEFAULT_FADE_IN_MS = 600`, `DEFAULT_FADE_OUT_MS = 350`.
- **Class `MenuMusicController(track_path=None, *, volume=0.40, fade_in_ms=600, fade_out_ms=350, enabled=None, mixer_backend=None)`**
  - **Menu Scoping & Single-Play Semantics:** Synced via `sync_screen_mode(screen_mode)` in `GriductiveApp`. Plays once without infinite looping (`pygame.mixer.music.play(loops=0, fade_ms=600)`) strictly on Start Menu launch (tracked via `has_played`), remaining silent during gameplay, Pause Menu, and upon returning to the Main Menu in the same app session. Smoothly fades out (`fadeout(350)`) when entering Puzzle Selector or Gameplay, and shuts down cleanly on `EXIT` or `QUIT`.
  - **Headless / CI Safety:** Automatically disables hardware mixer playback when `SDL_VIDEODRIVER=dummy` (unless a custom `mixer_backend` stub is injected for unit testing) and catches `pygame.error` / missing-file errors gracefully so CI and audio-less machines never crash.
  - **API:** `enabled`, `is_playing`, `has_played`, `volume`, `audio_available`, `set_volume(volume)`, `start(*, force=False) -> bool`, `stop(fade=True)`, `reset(*, replay=False)`, `sync_screen_mode(screen_mode)`, `shutdown()`.

---

## 5. Entry Point & Runtime Wiring (`Source/main.py` & `Source/griductive/core/puzzles/`)

All playable puzzles live as pure ADR-003 JSON files in `Source/griductive/core/puzzles/` (no hardcoded puzzles in `Source/main.py`):
- `01_sector_alpha_3x3.json` (`3×3`, starter chain)
- `02_sector_beta_3x3.json` (`3×3`, neighbor & counting deductions)
- `03_sector_gamma_4x4.json` (`4×4`, full 6-template grammar & all 4 ADR-003 region types)
- `04_sector_delta_4x4.json` (`4×4`, cross-region tactical board)
- `05_sector_epsilon_3x3.json` (`3×3`, row/col counting and same/different constraints)
- `06_sector_zeta_3x3.json` (`3×3`, neighbor & counting deductions with corner reveal)
- `07_sector_eta_4x4.json` (`4×4`, perimeter loop investigation)
- `08_sector_theta_4x4.json` (`4×4`, dual-center convergence and row counting)
- `09_sector_iota_4x4.json` (`4×4`, dense diagonal cipher and neighbor web)
- `10_sector_kappa_4x4.json` (`4×4`, explicit cells quad region & outer ring deductions)
- `11_sector_lambda_4x4.json` (`4×4`, opposite-corner reveal and cross-axial matrix)
- `12_sector_mu_5x5.json` (`5×5`, center-revealed 25-cell apex deduction cascade)

`Source/main.py` connects `GriductiveApp` to the official Role A `GameEngine` and Role E `LogicAgent` automatically when those modules are present on `main`, and falls back seamlessly to a true-entailment ADR-003 runtime while they are finalized:
- `LoadedPuzzle` & `load_puzzle_file(path)` — validates ADR-003 JSON files, enforces unique display names, resolves regions (`row`, `column`, `neighbors`, `cells`) in row-major order, and builds the initial `PublicState`.
- `DemoEngine` — fallback interactive engine implementing `from_loaded_puzzle()`, `public_state()`, `restart()`, `load_puzzle()`, and single-reveal `submit_verdict()` evaluated via true entailment over `PublicState` (`ACCEPTED`, `CONTRADICTED`, `NOT_PROVABLE`).
- `DemoAgent` — implements row-major forced `hint(state)`, `step(state)`, and non-blocking `solve(state, on_step=...)` strictly from `PublicState`.
- `discover_puzzle_files()`, `_try_build_production_runtime()`, `build_runtime()` — discovers JSON puzzles from `Source/griductive/core/puzzles/`, returning `(initial_state, engine, agent, options)` for `GriductiveApp`.
- `main()` — launches `GriductiveApp` with `show_start_menu=True` and the discovered runtime and puzzle catalog.

---

## 6. Controls & Keyboard Shortcuts

| Input | Action | Target Component |
| :--- | :--- | :--- |
| Start Menu: `↑`/`↓` or `W`/`S` | Move 4-corner bracket reticle focus between `START` and `EXIT` | `StartMenu.handle_key` |
| Start Menu: Left-click `START` / `Enter` / `Space` (on `START`) | Smooth transition into Puzzle Selector | `StartMenu` → `GriductiveApp.open_puzzle_selector` |
| Start Menu: Left-click `EXIT` / `Enter` (on `EXIT`) / `Esc` | Terminate application immediately | `StartMenu` → `GriductiveApp` |
| Puzzle Selector: `↑`/`↓` or `W`/`S` / Click row | Browse puzzles (synced with `120 ms` reticle snap & wireframe preview) | `PuzzleSelectorMenu` |
| Puzzle Selector: `DEPLOY` / Double-click row / `Enter` / `Space` | Smooth transition into active gameplay with selected puzzle | `PuzzleSelectorMenu` → `GriductiveApp.start_game` |
| Puzzle Selector: `BACK` / `Esc` | Smooth transition back to Main Menu | `PuzzleSelectorMenu` → `GriductiveApp.open_start_menu` |
| Left-click on board cell | Select card (and highlight `Clue.region_cells` if revealed) | `BoardRenderer` → `GriductiveApp.select_cell` |
| Arrow keys (`↑ ↓ ← →`) or `W`/`S`/`D` / `Shift+A` | Move selected cell across grid (synced with 120 ms reticle snap; bare `A` stays Auto Solve) | `GriductiveApp.move_selection` |
| Left-click `INNOCENT (I)` / Key `I` | Submit `innocent` verdict for selected unsolved card | `VerdictPanel` → `GriductiveApp.submit_verdict` |
| Left-click `CRIMINAL (C)` / Key `C` | Submit `criminal` verdict for selected unsolved card | `VerdictPanel` → `GriductiveApp.submit_verdict` |
| Left-click `LOAD (L)` / Key `L` | Open Load Puzzle Picker overlay (or reload when no catalog is registered) | `ControlsBar` → `ModalOverlay` (`load_picker`) |
| Left-click `RESTART (R)` / Key `R` | Open Confirm Restart guard when deductions exist, or restart immediately at initial state | `ControlsBar` → `ModalOverlay` / `GriductiveApp.restart` |
| Left-click `HINT (H)` / Key `H` | Request logical hint from agent | `ControlsBar` → `GriductiveApp.request_hint` |
| Left-click `AUTO SOLVE (A)` / Key `A` or `Space` | Start (or pause) non-blocking Auto Solve | `ControlsBar` → `GriductiveApp.start_auto_solve` |
| Gameplay `Esc` | Dismiss open overlay, or open **Pause Menu** (`Continue` [`Esc`/`C`], `Puzzle Selector` [`P`], `Main Menu` [`M`]) | `ModalOverlay` (`pause_menu`) |
| Modal keys (`↑`/`↓`, `W`/`S`, `Enter`, `Esc`, `P`, `M`, `R`, `Y`/`N`) | Navigate Pause Menu / Load Picker options, confirm primary modal action, or cancel/dismiss | `ModalOverlay.handle_key` |
| Window Close (`QUIT`) | Quit application immediately | `GriductiveApp.run` |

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
| `tests/test_gui_theme_primitives.py` | Graphic Realism palette tokens, layout constants, `load_font()` across all 11 bundled `.ttf` roles, cache & `SysFont` fallback, headless primitive drawing & clipping, and Boundary 4 check. |
| `tests/test_gui_avatar.py` | Name normalization, `gender-guesser` prediction, configurable fallbacks (`neutral`/`male`/`female`/`seeded`), deterministic seeding, theme-tokenized traits, all 15 hairstyles & 9 outfit cuts, LRU surface caching & `pygame.quit()` recovery, batch/cached performance benchmarks, board/dossier integration, and Boundary 4 check. |
| `tests/test_gui_board.py` | 3×3, 4×4, and 5×5 cell layout & rendering, `cell_at` hit-testing, semantic bands, reticle & Acid Lime hint overlay, `format_clue_text` & `wrap_clue_lines`, and no `logic` import check. |
| `tests/test_gui_verdict.py` | `VerdictFeedback` messaging/colors/headers for all 3 verdicts, engine submission behavior, button hit-testing & `I`/`C` shortcuts, Obsidian Inspector & telemetry split-rows (`SOLVED`, `UNSOLVED`, `CLUES`), dossier states, dual verdict button rest/hover/disabled pixel inversion, terminal feedback cards with amber diagonal stripes, and Boundary 4 isolation. |
| `tests/test_gui_card_reveal.py` | Single reveal path on manual play & Auto Solve, zero reveals on rejected verdicts, card-flip animation progression (`0.0 → 1.0`), no duplicate reveals, Boundary 4 check. |
| `tests/test_gui_clue_highlight.py` | Region highlighting for binary, counting, and fact clues; `select_clue` direct API; unrevealed card protection; deselection; Electric Cyan region & Acid Lime clue-source pip render verification; no grammar parsing in GUI. |
| `tests/test_gui_controls.py` | Hit-testing & shortcuts for all 4 controls, clean restart with no residual trace, hint surfacing (forced & stalled/unknown), Auto Solve stepping, puzzle load reset, 74px header/hover/loader/ticker rendering, 32px bottom bar & workspace geometry, Boundary 4 check. |
| `tests/test_gui_fx_animations.py` | `fx.py` easing/quantization/interpolation/effect curves, 260 ms card flip midpoint flash seam & 200 ms Signal Mint proof pulse, 120 ms reticle lock-on snap & padding contraction, 160 ms clue scan-in & 1.8 s breathing loop, `NOT_PROVABLE` amber pulse vs `CONTRADICTED` damped shake & card flash, 120 ms pixel-matrix step clock, 70 ms hover transitions, `app.restart()` animation reset, and Boundary 4 isolation. |
| `tests/test_gui_overlays_nav.py` | `overlays.py` 180 ms vertical wipe & 16px stripe slide, 70 ms button hover inversion, semantic accent rails for all 4 overlay kinds, automatic `PUZZLE SOLVED` banner on manual & Auto Solve completion, `LOAD PUZZLE` 3×3↔4×4 switching, full 4×4 6-clue-kind chain, `CONFIRM EXIT` & `CONFIRM RESTART` input isolation, Arrow/WASD reticle-synced grid navigation, 60 FPS headless smoke loop, and Boundary 4 isolation. |
| `tests/test_gui_menu.py` | `menu.py` Start Menu layout & hit-testing, `START`/`EXIT` mouse and keyboard navigation (`↑/↓`, `W/S`, `Enter`, `Space`, `Esc`), 180 ms entry wipe & 16px stripe slide, 120 ms reticle lock-on snap, 70 ms hover transition, 120 ms pixel loader clock, Acid Lime / Stark White / Signal Crimson visual token rendering, `GriductiveApp` Start Menu input isolation & timer pause, `main()` `show_start_menu=True` wiring, 60 FPS headless smoke loop, and Boundary 4 isolation. |
| `tests/test_gui_selector_pause_transitions.py` | ADR-003 JSON puzzle discovery & zero-guess true-entailment solving (confirming no hardcoded puzzles remain in `Source/main.py`), `PuzzleSelectorMenu` browsing/reticle/wireframe rendering, unified 3-phase `slide_curtain` (`Enter → Hold → Exit`) in both directions plus async `is_ready` hold and `none` instant mode, `PauseMenu` (`Continue`/`Puzzle Selector`/`Main Menu`) timer freeze & transitions, unified `menu ↔ selector ↔ game` transition verification (ensuring puzzle load during Hold never aborts Exit), and Boundary 4 isolation. |
