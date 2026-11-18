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
| `Source/griductive/gui/theme.py` | Centralized window config, Graphic Realism color tokens, layout constants, and cached `load_font()` loader with `SysFont` fallback. |
| `Source/griductive/gui/primitives.py` | Procedural Pygame drawing helpers (`draw_crosshair`, `draw_crosshairs`, `draw_reticle`, `draw_keycap`, `draw_diagonal_stripes`, `draw_pixel_loader`). |
| `Source/griductive/gui/fx.py` | Deterministic 60 FPS mechanical-optical animation helpers: easing (`ease_out_expo`, `ease_out_cubic`, `quantized_step`), interpolation, card-flip/flash seam, shake, amber pulse, and breathing math. |
| `Source/griductive/gui/assets/fonts/` | Bundled static Google Font `.ttf` files (5 families, 11 weights) wired into `theme.load_font()`. |
| `Source/main.py` | Playable application entry point; currently wires `GriductiveApp` with `build_demo_puzzle()`, `DemoEngine`, and `DemoAgent`. |
| `DESIGN.md` | Visual design system (Graphic Realism theme, color tokens, bundled fonts, UI specs, and 60 FPS animations). |
| `docs/decisions/ADR-002-gui-stack.md` | Architecture Decision Record documenting the choice of Pygame and async Auto Solve design. |
| `tests/test_gui_theme_primitives.py` | Tests Graphic Realism tokens, geometry constants, `load_font()` (all 11 fonts + cache + fallback), and headless rendering of procedural primitives. |
| `tests/test_gui_board.py` | Tests board layout ($3\times 3$, $4\times 4$), hit-testing, rendering, clue formatting, and import boundaries. |
| `tests/test_gui_verdict.py` | Tests verdict submission, refusal distinction (`NOT_PROVABLE` vs `CONTRADICTED`), buttons, and shortcuts. |
| `tests/test_gui_card_reveal.py` | Tests single reveal path, flip animation progression, and zero reveals on rejected verdicts. |
| `tests/test_gui_clue_highlight.py` | Tests `Clue.region_cells` highlighting across binary/counting/fact clues and Boundary 4 grammar isolation. |
| `tests/test_gui_controls.py` | Tests Load, Restart, Hint, and Auto Solve buttons, keyboard shortcuts, and state resets. |
| `tests/test_gui_fx_animations.py` | Tests Phase 5 `fx.py` easing/math, midpoint flash seam & proof pulse, 120 ms reticle lock-on snap, 160 ms clue scan-in & 1.8 s breathing, refusal micro-feedback, 120 ms pixel-matrix clock, and 70 ms hover transitions. |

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
|  [LMB] Select [I] Innocent [C] Criminal [H] Hint [A] Auto [R] [Esc] | DPLL  |
+-----------------------------------------------------------------------------+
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
  - **Sub-components & Layout Rects:** `board_renderer` (`BoardRenderer`), `verdict_panel` (`VerdictPanel`), `controls_bar` (`ControlsBar`), `workspace_rect`, `side_panel_rect`, `telemetry_row_rects` (`SOLVED`, `UNSOLVED`, `CLUES` 65%/35% split-row rects), `bottom_bar_rect`.
  - **State attributes:**
    - `state: PublicState | None`, `_initial_state: PublicState | None`
    - `selected_cell: Cell | None`, `selected_clue: Clue | None`, `highlight_cells: set[str]`, `hinted_cell: Cell | None`
    - `hint_message: str | None`, `is_auto_solving: bool`, `is_running: bool`
  - **State & Interaction Methods:**
    - `set_state(state)` — updates displayed `PublicState` and captures initial baseline if unset.
    - `select_cell(cell)` — selects a card, syncs `verdict_panel`, and sets `highlight_cells` to `set(clue.region_cells)` if revealed or `{cell}` otherwise.
    - `select_clue(clue)` — directly selects a revealed `Clue` and highlights `clue.region_cells`.
    - `submit_verdict(cell, status) -> VerdictResult | None` — calls `engine.submit_verdict(cell, status)`, refreshes `PublicState`, triggers `board_renderer.trigger_card_flip()` for newly revealed cells (plus synchronized proof pulse) or `board_renderer.trigger_cell_refusal()` on `NOT_PROVABLE` / `CONTRADICTED`, and updates `verdict_panel` feedback.
    - `on_auto_solve_step(step, new_state)` — callback handler for Auto Solve; diffs `new_state.revealed` to trigger flip animations and focuses the proved cell.
    - `load_puzzle(puzzle_source=None)` — stops Auto Solve, loads a new `PublicState` (or delegates to `engine.load_puzzle` / `engine.load`), and clears selections, highlights, feedback, and all active animations via `finish_animations()`.
    - `restart()` — stops Auto Solve, resets engine or restores `_initial_state`, and clears all UI traces and animations via `finish_animations()`.
    - `request_hint()` — queries `agent.hint(state)` (supports tuple, dataclass with `outcome`/`cell`/`forced_cell`, or dict), highlights the forced cell without modifying game state, and sets `hint_message`.
    - `step_auto_solve() -> bool` — advances one solver step via `solver.step(...)`.
    - `start_auto_solve()` / `stop_auto_solve()` — spawns a daemon `threading.Thread` invoking `solver.solve(state, on_step=...)` (falls back to `step_auto_solve()` if only `step` exists).
    - `update_animations(dt=1/FPS, mouse_pos=None)` / `finish_animations()` — deterministically advances or completes active animations across `controls_bar`, `verdict_panel`, and `board_renderer`.
  - **Rendering & Loop:**
    - `render_frame(dt=None)`, `_build_board_meta()`, `_build_telemetry_row_rects()`, `_render_header(mouse_pos=None)`, `_render_side_panel(mouse_pos=None)`, `_render_bottom_bar()`, `_render_empty_state()`
    - `run(max_frames=None)` — processes `QUIT`, `KEYDOWN`, and left-click `MOUSEBUTTONDOWN` events, passes clamped frame `dt` to `render_frame(dt=...)`, and ticks `FPS`.
- **Helper `launch_gui(state=None, engine=None, agent=None)`** — instantiates `GriductiveApp` and calls `run()`.

### 4.3 `Source/griductive/gui/board.py`
Renders the $N \times N$ board, axes, cards, highlights, and flip animations purely from `PublicState`.

- **Class `BoardRenderer(rect=None)`**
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
    - `update_animations(step=None, dt=None)` — deterministically advances all active board animations (supports legacy normalized flip `step` or `dt` in seconds, defaulting to `1.0 / FPS`).
    - `finish_animations()` — immediately completes/clears all active board animations.
  - **Static Inspection Helpers:**
    - `is_cell_revealed(cell, state) -> bool`
    - `get_revealed_clue(cell, state) -> Clue | None`
  - **Rendering:**
    - `render(surface, state, highlight_cells=None, selected_cell=None, hint_cell=None, clue_source_cell=None, advance_animations=True, dt=None)` — recalculates layout, draws tracked axes, cards, refusal overlays, expanding proof pulses, and the animated stark white `draw_reticle()`, then optionally ticks `update_animations(dt=dt)`.
    - `_render_headers(surface, n, selected_cell=None)` — draws tracked `JetBrains Mono` column letters (`A..`) and row numbers (`1..N`) with centered `4px` axis ticks; highlights the active column/row matching `selected_cell` in chalk white with an Acid Lime tick.
    - `_render_card(...)` — responsive typography across 3×3, 4×4, and 5×5 grids:
      - *Face-Down (`UNSOLVED`):* matte `#151820` body, coordinate + `[?]` top strip, character name & uppercase profession, recessed `#101218` `[ CLASSIFIED ]` slot with centered subtle `+` crosshair watermark (zero hidden-status leaks).
      - *Face-Up (`REVEALED`):* solid top semantic header band (Signal Mint `INNOCENT` with procedural checkmark or Signal Crimson `CRIMINAL` with procedural cross), name & uppercase profession separated by `1px` hairline, recessed `#101218` clue box rendering `wrap_clue_lines(format_clue_text(clue), ...)` with Electric Cyan operator emphasis and a `4×4 px` Acid Lime source pip when active.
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
- **Class `VerdictPanel(bounds)`**
  - Layout rects: `dossier_rect`, `btn_innocent_rect`, `btn_criminal_rect` (`44px` tall, `4px` center gap, enabled only when `selected_cell` is in `state.unsolved` and not in `state.proved`), `feedback_rect`, `feedback_header_rect` (`22px` solid status header).
  - Visual structure:
    - *Selected Dossier Inspector:* Electric Cyan `TARGET // CELL <COORD>` eyebrow, `Playfair Display` `24px` editorial serif character name, tracked uppercase `JetBrains Mono` profession, and public status pill (`UNSOLVED`, `INNOCENT`, `CRIMINAL` — Boundary 4).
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
- **Timing Constants (seconds):** `FLIP_DURATION_S=0.260`, `PROOF_PULSE_DURATION_S=0.200`, `RETICLE_SNAP_DURATION_S=0.120`, `CLUE_SCAN_DURATION_S=0.160`, `CLUE_BREATHE_PERIOD_S=1.800`, `REFUSAL_NOT_PROVABLE_DURATION_S=0.220`, `REFUSAL_CONTRADICTED_DURATION_S=0.240`, `REFUSAL_CARD_FLASH_DURATION_S=0.140`, `AUTO_SOLVE_TICK_S=0.120`, `HOVER_DURATION_S=0.070`, `MODAL_WIPE_DURATION_S=0.180`.
- **Easing & Quantization:** `clamp01(t)`, `ease_out_expo(t)`, `ease_out_cubic(t)`, `quantized_step(t, steps)`.
- **Interpolation & Motion:** `lerp(a, b, t)`, `lerp_color(c1, c2, t)`, `lerp_rect(r1, r2, t)`, `step_towards(current, target, max_delta)`.
- **Effect Curves:** `flip_scale(t)`, `is_flip_flash_frame(t)`, `damped_shake_offset(t)`, `amber_pulse_alpha(t)`, `breathing_alpha(elapsed_s)`.

### 4.10 `Source/griductive/gui/assets/fonts/`
Static `.ttf` font assets bundled for the Graphic Realism visual design system (`DESIGN.md`, Section 3.2) and loaded through `theme.load_font()`:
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
| `tests/test_gui_theme_primitives.py` | Graphic Realism palette tokens, layout constants, `load_font()` across all 11 bundled `.ttf` roles, cache & `SysFont` fallback, headless primitive drawing & clipping, and Boundary 4 check. |
| `tests/test_gui_board.py` | 3×3, 4×4, and 5×5 cell layout & rendering, `cell_at` hit-testing, semantic bands, reticle & Acid Lime hint overlay, `format_clue_text` & `wrap_clue_lines`, and no `logic` import check. |
| `tests/test_gui_verdict.py` | `VerdictFeedback` messaging/colors/headers for all 3 verdicts, engine submission behavior, button hit-testing & `I`/`C` shortcuts, Obsidian Inspector & telemetry split-rows (`SOLVED`, `UNSOLVED`, `CLUES`), dossier states, dual verdict button rest/hover/disabled pixel inversion, terminal feedback cards with amber diagonal stripes, and Boundary 4 isolation. |
| `tests/test_gui_card_reveal.py` | Single reveal path on manual play & Auto Solve, zero reveals on rejected verdicts, card-flip animation progression (`0.0 → 1.0`), no duplicate reveals, Boundary 4 check. |
| `tests/test_gui_clue_highlight.py` | Region highlighting for binary, counting, and fact clues; `select_clue` direct API; unrevealed card protection; deselection; Electric Cyan region & Acid Lime clue-source pip render verification; no grammar parsing in GUI. |
| `tests/test_gui_controls.py` | Hit-testing & shortcuts for all 4 controls, clean restart with no residual trace, hint surfacing (forced & stalled/unknown), Auto Solve stepping, puzzle load reset, 74px header/hover/loader/ticker rendering, 32px bottom bar & workspace geometry, Boundary 4 check. |
| `tests/test_gui_fx_animations.py` | `fx.py` easing/quantization/interpolation/effect curves, 260 ms card flip midpoint flash seam & 200 ms Signal Mint proof pulse, 120 ms reticle lock-on snap & padding contraction, 160 ms clue scan-in & 1.8 s breathing loop, `NOT_PROVABLE` amber pulse vs `CONTRADICTED` damped shake & card flash, 120 ms pixel-matrix step clock, 70 ms hover transitions, `app.restart()` animation reset, and Boundary 4 isolation. |
