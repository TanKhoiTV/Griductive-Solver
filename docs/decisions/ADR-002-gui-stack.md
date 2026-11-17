# ADR-002: GUI stack

## Status

Proposed

## Date

2026-11-14

## Context

Section 4.1 of the project specification requires a graphical user interface (GUI) to reimplement the Griductive game, with strict separation between the Game Engine and the Logic Agent. The interface must display:
- The grid with row (1 to $N$) and column ($A$ to letter) coordinates.
- Character display names, professions, and status badges (criminal, innocent, unknown).
- Face-up and face-down cards.
- Player verdict input with the two specific rejection reasons (`NOT_PROVABLE` vs `CONTRADICTED`).
- Visual clue highlighting that highlights referenced and counted cells on selection.
- Four mandatory controls: Load, Restart, Hint, and Auto Solve.

Boundary 4 in `docs/role-split-and-boundaries.md` dictates that the GUI makes only coarse calls into `GameEngine` (`public_state()`, `submit_verdict()`) and `LogicAgent` (`hint()`, `solve()`), and must never construct CNF clauses or invoke DPLL directly. Furthermore, Auto Solve and Hint involve repeated SAT queries and entailment checks; running them synchronously on the UI thread would block frame redraws and freeze input handling (see ADR-009).

Section 4.7 requires a 5 to 10 minute video demonstration of manual gameplay, hints, and Auto Solve, uploaded to Google Drive and linked in `Report.pdf`.

Issue #8 delegates the choice of GUI framework to Role B (`zetomis-was-taken`). The stack must run reliably on Python 3.11 and 3.12 without external system-level package managers, support card animations and highlight overlays cleanly, stream Auto Solve progress asynchronously, and allow straightforward video capture.

## Decision

We select **Pygame** (`pygame>=2.5.0`) as the GUI stack for Griductive Solver.

### 1. Rendering and Game Loop

The GUI will be implemented under `Source/griductive/gui/` using Pygame's standard immediate-mode event loop with a frame rate capped at 60 FPS (`pygame.time.Clock().tick(60)`).
- **Grid and Card Rendering:** Cards are rendered as rounded rectangle surfaces displaying the character's coordinate, display name, and profession. Face-down cards conceal their clue until flipped; face-up cards render the clue summary. Status borders reflect current verdicts (`criminal` in red, `innocent` in green, `unsolved` in neutral/card-back styling).
- **Clue Highlighting:** Clicking or hovering over an active revealed clue highlights all referenced member cells (resolved via `Clue.region_cells` per Boundary 4 and ADR-003) with a distinct translucent overlay or colored border.
- **Controls & Verdict Dialogs:** Dedicated buttons for Load (file selector / preset picker), Restart, Hint, and Auto Solve. Rejections display visual alert panels explicitly differentiating `NOT_PROVABLE` (unforced guess) from `CONTRADICTED` (violates known clues).

### 2. Asynchronous Auto Solve & Boundary 4 Progress Reporting

To prevent freezing the UI loop during SAT computations while strictly respecting Boundary 4 and ADR-009:
- When the user triggers "Auto Solve", the GUI spawns a single background worker thread (`threading.Thread(target=..., daemon=True)`).
- The worker invokes `LogicAgent.solve(engine, on_step=callback)`.
- On each accepted deduction step, the callback receives `(DeductionStep, PublicState)`. The worker posts a custom Pygame event to the main event queue:
  ```python
  pygame.event.post(pygame.event.Event(AUTO_SOLVE_STEP_EVENT, {"step": step, "state": state}))
  ```
- Because `pygame.event.post()` is thread-safe, the main Pygame event loop consumes `AUTO_SOLVE_STEP_EVENT` in its regular `pygame.event.get()` dispatch on the main thread, updates the displayed `PublicState`, triggers a card-flip animation, and displays deduction telemetry (step number, proved status, revealed clue).
- While Auto Solve is running, conflicting interactive controls (manual verdict clicks, Load, Restart) are locked out. A "Pause / Cancel" button toggles a threading cancellation event checked by the worker between steps.

### 3. Demonstration Video Recording (§4.7)

Pygame renders directly into a hardware-accelerated fixed-resolution window (e.g., 1280x720 or 1024x768):
- Video recording will be captured directly using standard desktop screen recording software (OBS Studio or OS-native recorders like SimpleScreenRecorder on Linux / Xbox Game Bar on Windows) capturing the application window at 1080p / 60 FPS.
- The 5–10 minute demonstration will follow a scripted sequence:
  1. Overview of the board, coordinates, character metadata, and initial face-up cards ($KB_0$).
  2. Manual play: submitting a valid forced verdict, demonstrating the reveal transition.
  3. Rejection demonstration: submitting an unprovable guess (`NOT_PROVABLE`) and an impossible verdict (`CONTRADICTED`).
  4. Clue highlighting across different clue kinds (FACT, SAME/DIFFERENT, EXACTLY/AT_LEAST/AT_MOST).
  5. Hint execution (identifying forced cell without peeking at hidden state).
  6. Auto Solve in action with real-time step-by-step visual deductions on 3x3 and 4x4 boards.
  7. Verification pre-flight execution and CLI entry point overview.

### 4. Dependencies

Add `pygame>=2.5.0` to `requirements.txt`. Pygame provides self-contained binary wheels for Windows, macOS, and Linux on Python 3.11 and 3.12, requiring zero system package installations or external C library configurations.

## Alternatives Considered

### PySide6 / PyQt6

- **Pros:** Native desktop UI controls, built-in model-view architecture, and robust `QThread` with Qt signals.
- **Cons:** Very large binary wheel size (~150 MB), complex QSS stylesheets needed to style game cards, potential Wayland / font packaging quirks across student Linux installations, and heavier licensing constraints (LGPL/GPL).
- **Rejected:** Excessive complexity and binary footprint for a grid-based card deduction game that benefits from straightforward 2D canvas drawing.

### Web GUI (FastAPI / Flask + HTML/JS/CSS)

- **Pros:** Flexible modern card styling via CSS, native asynchronous streaming via WebSockets or Server-Sent Events (SSE), easy browser-based screen recording.
- **Cons:** Introduces a multi-language split (Python + JavaScript), requires local port binding which can fail due to port collisions or local firewall restrictions during grading, and contradicts the requirement for a self-contained single-process entry point (`python Source/main.py`).
- **Rejected:** Adds unnecessary distributed architecture complexity and runtime failure modes compared to a native Python window.

### Tkinter

- **Pros:** Standard library inclusion with zero external pip dependencies.
- **Cons:** Archaic canvas rendering capabilities, poor cross-platform font rendering and DPI scaling, difficult to implement smooth card flipping, highlight overlays, and modern game aesthetics.
- **Rejected:** Visual quality, responsive animation, and card presentation are too limited to deliver a compelling 4.1 GUI and 4.7 video.

## Consequences

- Pygame (`pygame>=2.5.0`) is added to `requirements.txt`.
- GUI code lives in `Source/griductive/gui/` and obeys the one-way import hierarchy (`core` ← `logic` ← `bench` ← `gui`).
- Multi-threading is isolated entirely inside the GUI presentation layer; `GameEngine` and `LogicAgent` remain synchronous, thread-agnostic, and easily testable.
- The UI communicates with the game core solely through `PublicState` and the defined Boundary 4 APIs.
- Resolves Issue #8 and unblocks Milestone 3 GUI development.
