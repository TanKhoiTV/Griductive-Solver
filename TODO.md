# GUI Revamp Roadmap & Checklist (`TODO.md`)

Tracking the end-to-end visual and interactive overhaul of the **Griductive Solver** GUI (`Source/griductive/gui/`) following the *Graphic Realism / Tactical Deduction Terminal* specification in [`DESIGN.md`](DESIGN.md) and structural contracts in [`docs/gui-structure.md`](docs/gui-structure.md).

> **Guardrails (apply to every phase):**
> - Preserve Boundary 4 isolation (render strictly from `PublicState`, no hidden-status leaks, highlight strictly from `Clue.region_cells`, keep ADR-009 single reveal path).
> - Keep all UI copy strictly in concise technical **English**.
> - Keep existing public APIs backward-compatible so the GUI test suite remains green after every phase.
> - Update `docs/gui-structure.md` (and `DESIGN.md` if any design token/behavior changes) in the same branch/PR per `AGENTS.md`.
> - Run `pytest -q`, `ruff check .`, and `python tools/verify_submission.py .` before committing each phase.

---

## Phase 1 — Design System Foundation (`theme.py` + `primitives.py`)

Build the reusable visual tokens, font loader, and procedural Pygame drawing helpers first so all downstream components share one consistent language.

- [x] **Update `Source/griductive/gui/theme.py`**
  - [x] Replace legacy slate palette with the *Graphic Realism* tokens from `DESIGN.md` (Obsidian `#0B0C0E`, Graphite `#12141A`, Chalk White `#ECEEF2`, Silver `#B8BDC7`, Acid Lime `#C8FF00`, Signal Mint `#00E676`, Signal Crimson `#FF2A42`, Hazard Amber `#FFB800`, Electric Cyan `#38BDF8`).
  - [x] Preserve any legacy constant aliases imported by existing tests until all components migrate.
  - [x] Update geometry constants (`CARD_CORNER_RADIUS = 2`, header height `74px`, bottom utility bar height `32px`, inspector panel width `270px`).
  - [x] Implement cached `load_font(role, size)` loading the 11 bundled static `.ttf` files in `Source/griductive/gui/assets/fonts/` (`Oxanium`, `Barlow Condensed`, `Playfair Display`, `Space Grotesk`, `JetBrains Mono`) with graceful `pygame.font.SysFont` fallback for headless/CI environments.
- [x] **Create `Source/griductive/gui/primitives.py`**
  - [x] `draw_crosshairs(...)` — subtle `+` registration crosshairs for viewport corners, panels, and unsolved card watermarks.
  - [x] `draw_reticle(...)` — signature stark white 4-corner bracket reticle (`┌ ┐ / └ ┘`) with `1px` dark outer halo.
  - [x] `draw_keycap(...)` — compact inverted keycap hint pills (`[L]`, `[R]`, `[H]`, `[A]`, `[I]`, `[C]`).
  - [x] `draw_diagonal_stripes(...)` — clipped `45°` matte diagonal stripe fills for overlays and refusal accents.
  - [x] `draw_pixel_loader(...)` — procedural `7×7` pixel-matrix activity emblem with quantized Acid Lime pixels.
- [x] **Phase 1 Verification**
  - [x] Add unit tests covering `load_font()` (including fallback behavior) and procedural primitive rendering without crashes on headless `SDL_VIDEODRIVER=dummy`.
  - [x] Confirm all existing tests pass (`pytest -q`, `ruff check .`, `verify_submission.py`).

---

## Phase 2 — Viewport Frame, Header & `ControlsBar` (`controls.py` + `app.py`)

Establish the Marathon-inspired outer HUD frame, header controls, telemetry ticker, and bottom shortcut bar.

- [x] **Restyle `Source/griductive/gui/controls.py` (`ControlsBar`)**
  - [x] Top `74px` obsidian bar (`#0F1115`) with `1px` bottom hairline (`#262A34`).
  - [x] Left identity cluster: `GRIDUCTIVE // SOLVER` (`Barlow Condensed` + `JetBrains Mono`), Acid Lime live status pip, and board/KB metadata readout.
  - [x] Right action controls (`34px` height, `2px` corner radius, integrated keycap badges):
    - [x] `LOAD [L]` & `RESTART [R]` — dark slate with stark chalk-white border inversion on hover.
    - [x] `HINT [H]` — Electric Cyan tactical outlined button inverting to solid cyan on hover.
    - [x] `AUTO SOLVE [A]` — hero solid **Acid Lime `#C8FF00`** CTA with dark ink; flips to dark obsidian with pulsing Lime border + `draw_pixel_loader()` + `SOLVING...` when active.
  - [x] Lower `22px` monochrome telemetry/hint ticker strip (`> HINT: ...` / solver step readout).
- [x] **Update shell layout in `Source/griductive/gui/app.py`**
  - [x] Paint root `#0B0C0E` canvas with viewport corner registration crosshairs.
  - [x] Add `32px` bottom utility bar (`[LMB] Select`, `[I] Innocent`, `[C] Criminal`, `[H] Hint`, `[A] Auto Solve`, `[R] Restart`, `[Esc] Quit` + right-aligned `DPLL // BOUNDARY-4` tag).
  - [x] Adjust `board_renderer` and `verdict_panel` bounding rects to fit cleanly between top header (`74px`) and bottom utility bar (`32px`).
- [x] **Phase 2 Verification**
  - [x] Verify `tests/test_gui_controls.py` passes (hit-testing, shortcuts, active state, hint strip).
  - [x] Run `python Source/main.py` for visual inspection.

---

## Phase 3 — Tactical Board & Character Cards (`board.py` + `clue_view.py`)

Overhaul the $N \times N$ board and cards for razor-sharp scanability across 3×3, 4×4, and 5×5 puzzles.

- [x] **Axis headers (`A..`, `1..`)**
  - [x] Render tracked `JetBrains Mono` labels with centered `4px` axis ticks.
  - [x] Highlight active column/row header matching `selected_cell`.
- [x] **Face-Down (`UNSOLVED`) cards**
  - [x] `#151820` matte surface, `1px #262A34` border, centered subtle `+` crosshair watermark.
  - [x] Coordinate (`A1`) + `[?]` top header, character name (`Space Grotesk`), uppercase profession (`JetBrains Mono`), recessed `[ CLASSIFIED ]` slot.
  - [x] Verify zero hidden-status leakage (Boundary 4).
- [x] **Face-Up (`REVEALED`) cards**
  - [x] Solid `22px` top semantic header band: Signal Mint `#00E676` (`✓ INNOCENT`) or Signal Crimson `#FF2A42` (`✕ CRIMINAL`).
  - [x] Compact name & profession header separated by `1px` hairline.
  - [x] Recessed `#101218` terminal clue box rendering `format_clue_text()` with Electric Cyan operator emphasis (`FACT:`, `EXACTLY k`, `SAME STATUS:`, `DIFFERENT:`).
  - [x] Verify clean typography scaling/wrapping on both `3×3` and `4×4` (and `5×5`) boards.
- [x] **Selection, Clue Region & Hint Overlays**
  - [x] Draw `draw_reticle()` around `selected_cell`.
  - [x] Highlight `Clue.region_cells` with `2px` Electric Cyan perimeter, translucent wash `(56, 189, 248, 32)`, and corner targeting dots; mark active clue source card with an Acid Lime corner pip.
  - [x] Highlight hinted forced cell with an Acid Lime outline + `FORCED` micro-tag.
- [x] **Phase 3 Verification**
  - [x] Verify `tests/test_gui_board.py` and `tests/test_gui_clue_highlight.py` pass.

---

## Phase 4 — Obsidian Side Inspector & `VerdictPanel` (`verdict_panel.py` + `app.py`)

Upgrade the right sidebar into a high-contrast tactical dossier inspector with unmistakable verdict feedback.

- [x] **Top Telemetry Split-Rows (`app.py`)**
  - [x] Render two-tone split rows (`#1A1D25` label left | `#B8BDC7` silver value chip with dark ink right) for `SOLVED`, `UNSOLVED`, and `CLUES`.
- [x] **Selected Dossier Inspector (`verdict_panel.py`)**
  - [x] Eyebrow `TARGET // CELL <COORD>` in Electric Cyan.
  - [x] Character display name in **Editorial Serif (`Playfair Display`)** paired with tracked uppercase `JetBrains Mono` profession and public status pill.
- [x] **Adjacent Dual Verdict Action Bar**
  - [x] Side-by-side `[I] INNOCENT` (Signal Mint) and `[C] CRIMINAL` (Signal Crimson) buttons with dark-tinted rest state, solid color inversion on hover, and muted disabled state for already-proved cells.
- [x] **Structured `VerdictFeedback` Terminal Card**
  - [x] Solid `22px` colored status header + `#0D0E12` monospace explanation box:
    - [x] `ACCEPTED` → Signal Mint (`[✓] VERDICT ACCEPTED`).
    - [x] `NOT_PROVABLE` → Hazard Amber + diagonal amber accent (`[!] REFUSAL: NOT PROVABLE`).
    - [x] `CONTRADICTED` → Signal Crimson (`[✕] REFUSAL: CONTRADICTED`).
- [x] **Phase 4 Verification**
  - [x] Verify `tests/test_gui_verdict.py` passes.

---

## Phase 5 — 60 FPS Mechanical-Optical Animation System (`fx.py`, `board.py`, `verdict_panel.py`, `controls.py`)

Add snappy, deterministic, digital-optical animations (zero cartoony bounce) while keeping tests fast and deterministic.

- [x] **Create `Source/griductive/gui/fx.py` *(or helper module)***
  - [x] Implement `ease_out_expo(t)`, `ease_out_cubic(t)`, and `quantized_step(t, steps)`.
- [x] **Implement Animation Catalog (`DESIGN.md` Section 6)**
  - [x] **Card Reveal Flip (`260 ms`):** `ease_out_cubic` horizontal squeeze + 2-frame vertical white/Acid Lime flash seam at midpoint `0.5` + expanding Signal Mint proof pulse (`200 ms`).
  - [x] **Reticle Lock-On Snap (`120 ms`):** Smooth `ease_out_expo` interpolation of the 4-corner reticle `(x, y, w, h)` with inward lock-on contraction (`+6px → +2px`).
  - [x] **Clue Region Scan-In (`160 ms` + `1.8 s` loop):** Top-to-bottom cyan scanline sweep on entry + subtle breathing border alpha pulse.
  - [x] **Refusal Micro-Feedback:** Subtle Hazard Amber border pulse (`220 ms`, no shake) for `NOT_PROVABLE`; damped horizontal micro-shake (`240 ms`) + Crimson border flash for `CONTRADICTED`.
  - [x] **Auto Solve Pixel-Matrix (`120 ms` step):** Quantized Acid Lime pixel heartbeat while `is_auto_solving` is active.
  - [x] **Crisp Hover Transitions (`70 ms`):** Fast button state inversion.
- [x] **Determinism & Test Safety**
  - [x] Ensure `update_animations()` and `finish_animations()` stay deterministic; verify `tests/test_gui_card_reveal.py` passes without flaky timing.

---

## Phase 6 — Modal Banners, Navigation Polish & Final QA (`overlays.py`, `app.py`, docs)

Complete the game loop with full-width Marathon-style overlays, keyboard navigation, and final submission checks.

- [x] **Create `Source/griductive/gui/overlays.py`**
  - [x] **Puzzle Solved Banner:** Full-width `#0B0C0E` band over dimmed board with `45°` diagonal matte stripes on the right wing, `PUZZLE SOLVED` headline, completion stats, and adjacent inverted buttons (`LOAD NEXT` / `RESTART`).
  - [x] **Load Puzzle Picker Overlay:** Allow selecting between available built-in / file-based puzzles (3×3, 4×4, and core loader puzzles once Role A merges).
  - [x] **Optional Confirm Exit / Restart Overlay** (`Esc` confirmation banner).
- [x] **Input & Quality-of-Life Polish**
  - [x] Add Arrow-key / WASD board navigation synced with the animated selection reticle.
  - [x] Wire official `GameEngine` (Role A) and `LogicAgent` (Role E) in `Source/main.py` once available on `main` *(auto-detected via `_try_build_production_runtime()` with seamless 3×3 + 4×4 fallback until Role A/E merge)*.
- [x] **Documentation Sync & Final Verification**
  - [x] Update [`docs/gui-structure.md`](docs/gui-structure.md) to reflect all new/updated modules, constants, rects, animations, and tests.
  - [x] Cross-check and update [`DESIGN.md`](DESIGN.md) with any deliberate adjustments made during implementation.
  - [x] Run full pre-flight suite: `pytest -q`, `ruff check .`, `python tools/verify_submission.py .`.
  - [x] Smoke-test recording readiness at `60 FPS` for the §4.7 demonstration video.
