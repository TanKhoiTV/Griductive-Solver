# Griductive Solver — Visual Design System (`DESIGN.md`)

> **Aesthetic Direction:** *Graphic Realism / Tactical Deduction Terminal*
> Inspired by the neo-Swiss brutalist industrial sci-fi UI language of *Marathon* — adapted into an original, high-precision visual identity purpose-built for **Griductive Solver** (`pygame>=2.5.0`, `1100 × 760`, `60 FPS`, **English-only UI**).

---

## 1. Design Philosophy & Visual Identity

Griductive is a formal logic deduction game: every verdict must be provable, guesses are strictly rejected, and every revealed card expands a structured knowledge base. The interface should feel like a **calibrated tactical deduction terminal** — stark, razor-sharp, legible at a glance, and unapologetically graphic.

### Core Principles

1. **Flat Graphic Precision over Faux-3D**
   - Eliminate soft drop shadows, glossy gradients, and blurry glassmorphism.
   - Establish hierarchy through **extreme tonal contrast** (matte obsidian vs. chalk white), **1px structural hairlines**, and **high-voltage functional accent blocks**.
2. **Chromatic Restraint + High-Voltage Signal Accents**
   - Roughly **85%** of the viewport stays in calibrated matte obsidian/graphite neutrals, **10%** in crisp off-white/silver typography and inverted controls, and **5%** in high-saturation functional signals (**Acid Lime**, **Signal Mint**, **Signal Crimson**, **Hazard Amber**, **Electric Cyan**).
   - Color is never decorative wallpaper — every saturated color encodes an immediate logical or interactive meaning.
3. **Intentional Typographic Tension**
   - Contrast **angular technical display** & **monospace telemetry** against selective **high-contrast editorial serif** headings (for modal titles, puzzle headers, or character dossier titles). This editorial-meets-industrial contrast defines the signature visual personality.
4. **Tactical Framing & Micro-Telemetry**
   - Subtle viewport corner registration crosshairs (`+`), blueprint grid markers behind unsolved slots, inverted keycap pills (`[I]`, `[C]`, `[H]`, `[A]`), diagonal matte stripes on overlays, and a **4-corner bracket selection reticle (`┌ ┐ / └ ┘`)**.
5. **Strict Boundary 4 Visual Integrity**
   - Face-down cards **never** hint at hidden statuses via subtle tinting, glow, or icon leaks.
   - Clue region highlights render strictly from `Clue.region_cells` provided by `PublicState`.
6. **English-Only UI Copy**
   - All visible UI text — headers, navigation controls, button labels, card metadata, formatted clues, refusal explanations, telemetry readouts, keyboard hints, and modal overlays — **must be written in concise, technical English**.
   - Keep micro-copy crisp and scannable (e.g., `VERDICT ACCEPTED`, `REFUSAL: NOT PROVABLE`, `REFUSAL: CONTRADICTED`, `CLASSIFIED`, `SOLVING...`).

---

## 2. Color System & Theme Tokens

All colors below are specified in both **Hex** and **Pygame RGB/RGBA tuples** so they map cleanly into `Source/griductive/gui/theme.py`.

### 2.1 Base & Surface Neutrals (85% Visual Weight)

| Token | Hex | Pygame RGB | Role & Usage |
| :--- | :--- | :--- | :--- |
| `COLOR_BG` | `#0B0C0E` | `(11, 12, 14)` | Root void obsidian canvas |
| `COLOR_HEADER_BG` | `#0F1115` | `(15, 17, 21)` | Top control bar & bottom shortcut footer |
| `COLOR_SURFACE` | `#12141A` | `(18, 20, 26)` | Side inspector panel, modal backdrop surface |
| `COLOR_SURFACE_ELEVATED` | `#1A1D25` | `(26, 29, 37)` | Nested telemetry rows, inactive tabs, secondary buttons |
| `COLOR_SURFACE_BORDER` | `#262A34` | `(38, 42, 52)` | Default `1px` structural hairlines & dividers |
| `COLOR_BORDER_STRONG` | `#3F4554` | `(63, 69, 84)` | Emphasized container borders & hovered neutral controls |
| `COLOR_GRID_CROSSHAIR` | `#222630` | `(34, 38, 48)` | Background `+` registration marks & empty grid crosshairs |
| `COLOR_CARD_BACK` | `#151820` | `(21, 24, 32)` | Face-down (`UNSOLVED`) card body |
| `COLOR_CARD_BACK_ACCENT` | `#1F2430` | `(31, 36, 48)` | Face-down inner frame / subtle diagonal or crosshair motif |
| `COLOR_CARD_BG` | `#171A22` | `(23, 26, 34)` | Face-up (`REVEALED`) card body |

### 2.2 High-Contrast Ink & Inverted Surfaces (10% Visual Weight)

| Token | Hex | Pygame RGB | Role & Usage |
| :--- | :--- | :--- | :--- |
| `COLOR_TEXT_PRIMARY` | `#ECEEF2` | `(236, 238, 242)` | Primary chalk-white text, titles, active labels |
| `COLOR_TEXT_SECONDARY` | `#A7AEBD` | `(167, 174, 189)` | Professions, secondary descriptions, coordinate headers |
| `COLOR_TEXT_MUTED` | `#636A7B` | `(99, 106, 123)` | Metadata serials, disabled labels, subtle watermarks |
| `COLOR_INK_DARK` | `#0B0C0E` | `(11, 12, 14)` | High-contrast dark text on Acid Lime, Chalk White, or Silver fills |
| `COLOR_INVERT_BG` | `#ECEEF2` | `(236, 238, 242)` | Primary white inverted buttons / active tabs / selection reticle |
| `COLOR_VALUE_CHIP_BG` | `#B8BDC7` | `(184, 189, 199)` | Split-row telemetry value chips (cool technical silver) |

### 2.3 Signature System Accent — Acid Lime

Reserved strictly for **hero calls-to-action**, **active system states**, and **AI forced-hint markers** so it commands instant visual focus.

| Token | Hex | Pygame RGB | Role & Usage |
| :--- | :--- | :--- | :--- |
| `COLOR_ACCENT_LIME` | `#C8FF00` | `(200, 255, 0)` | Primary `AUTO SOLVE` CTA fill, live status pips, active counter badges, forced-hint reticle |
| `COLOR_ACCENT_LIME_HOVER` | `#DBFF52` | `(219, 255, 82)` | Hover state for Acid Lime CTA |
| `COLOR_ACCENT_LIME_BG` | `#1F260B` | `(31, 38, 11)` | Subtle dark tint behind Acid Lime status banners |

### 2.4 Semantic Domain Colors (Status, Refusals & Highlights)

| Semantic State | Primary Stroke / Fill | Dark Surface Tint | Usage & Accessibility Icon |
| :--- | :--- | :--- | :--- |
| **`INNOCENT` / `ACCEPTED`** | `#00E676` `(0, 230, 118)` | `#0D261A` `(13, 38, 26)` | Signal Mint — Proved innocent cards, `VERDICT ACCEPTED` box, `[✓]` badge |
| **`CRIMINAL` / `CONTRADICTED`** | `#FF2A42` `(255, 42, 66)` | `#2D0E14` `(45, 14, 20)` | Signal Crimson — Proved criminal cards, `CONTRADICTED` refusal, `[✕]` badge |
| **`NOT_PROVABLE` (Speculative)** | `#FFB800` `(255, 184, 0)` | `#2B2009` `(43, 32, 9)` | Hazard Amber — `NOT_PROVABLE` refusal (distinct from contradiction), `[!]` badge |
| **`UNSOLVED` (Face-Down)** | `#6E7687` `(110, 118, 135)` | `#151820` `(21, 24, 32)` | Tactical Slate — Concealed cards, `[?]` badge |
| **Clue Region Highlight** | `#38BDF8` `(56, 189, 248)` | `(56, 189, 248, 34)` | Electric Cyan — `Clue.region_cells` border, translucent wash, & clue keyword callouts |
| **Active Selection Reticle** | `#F4F5F7` `(244, 245, 247)` | `#0B0C0E` outline | Stark white 4-corner bracket reticle with 1px dark outer halo for contrast on any card |

> **Colorblind Readiness:** Every semantic status pairs color with a **distinct geometric glyph** (`✓`, `✕`, `!`, `?`, `◎`) and **explicit uppercase text tag**, ensuring full legibility without relying on hue alone.

### 2.5 Procedural Character Avatar Tokens (`theme.py` + `avatar.py`)

Minimalist, faceless circular user icons (inspired by clean default profile silhouettes: circular medallion + faceless circular head + flat geometric hair cap + smooth domed shoulders clipped cleanly to the medallion with a single-shape neckline cue) add rapid visual anchors to board cards and the Dossier Inspector while staying strictly subordinate to the 5% high-voltage semantic signals. Every avatar color is sourced from `theme.py` tokens rather than ad-hoc random RGB values:

| Token / Palette | Hex / Range | Role & Usage |
| :--- | :--- | :--- |
| `COLOR_AVATAR_BG` | `#0E1117` `(14, 17, 23)` | Recessed matte portrait well inside character cards & dossier |
| `COLOR_AVATAR_HALO` | `#1D222E` `(29, 34, 46)` | Circular medallion backplate giving luminance separation behind dark silhouettes |
| `COLOR_AVATAR_FRAME` | `#262A34` (`COLOR_SURFACE_BORDER`) | Crisp `1px` structural frame with subtle `3px` corner micro-ticks |
| `COLOR_AVATAR_SPECULAR` | `#ECEEF2` (`COLOR_TEXT_PRIMARY`) | Subtle highlight blend target for corner ticks and beanie cuffs |
| `AVATAR_SKIN_PALETTE` | 6 calibrated tones (`#EECEB8` → `#764E3A`) | Realistic warm-to-deep skin tones tuned for dark obsidian contrast |
| `AVATAR_HAIR_PALETTE` | 7 calibrated tones (`#2A2E3A` → `#C4CAD6`) | Graphite jet, espresso, chestnut, auburn, honey, ash, and tactical silver |
| `AVATAR_SHIRT_PALETTE_*` | Desaturated male / female / neutral pools | Muted tactical navy, petrol, olive, plum, rose, ochre, sage, and slate |
| `AVATAR_SHIRT_ACCENT_PALETTE` | Silver, chalk, muted steel, charcoal | Contrast-checked minimalist collar/neckline cues |

---

## 3. Typography System & Google Fonts Guide

The Marathon design language achieves its distinct character by combining **4 intentional typographic voices** rather than using a single generic sans-serif everywhere.

### 3.1 Typographic Voices & Hierarchy

| Voice | Role in Griductive Solver | Style Characteristics | Size (`1100×760`) |
| :--- | :--- | :--- | :--- |
| **1. Tech Display** | App wordmark (`GRIDUCTIVE`), screen/modal banners (`SYSTEM READY`, `CASE SOLVED`), section headers | Angular, chamfered or condensed industrial sans, ALL-CAPS, generous tracking | `22–34 px` |
| **2. Editorial Serif** | Character dossier name in Inspector (`ALICE`), Victory / Ability-style modal headline | High-contrast condensed serif — creates sharp contrast against monospace UI | `22–28 px` |
| **3. UI Geometric Sans** | Card character names, primary buttons (`AUTO SOLVE`, `INNOCENT`, `CRIMINAL`), control labels | Crisp neo-grotesque / geometric sans, Bold/SemiBold, uppercase for buttons | `12–15 px` |
| **4. Technical Monospace** | Coordinates (`A1`..`D4`), formatted clues (`EXACTLY 2`), telemetry counts, keycap pills (`[I]`), refusal logs | Tabular numerals, razor-sharp legibility at small sizes, clean operators (`!=`, `=`) | `10–13 px` |

### 3.2 Installed Google Fonts (`Source/griductive/gui/assets/fonts/`)

The repository bundles **5 open-source (OFL) Google Font families (11 static `.ttf` files, ~1.12 MB total)** under `Source/griductive/gui/assets/fonts/` for direct loading via `pygame.font.Font(...)`. Because the entire UI is written in **English**, every face is tuned for crisp uppercase display, tabular telemetry, and editorial contrast.

| Role | Font Family | Bundled `.ttf` Files | Usage in Griductive Solver |
| :--- | :--- | :--- | :--- |
| **Tech Display** | **Oxanium** | `Oxanium-SemiBold.ttf`, `Oxanium-Bold.ttf` | Angular sci-fi headers (`SYSTEM READY`, `CASE SOLVED`), section titles, modal banners |
| **Condensed Wordmark** | **Barlow Condensed** | `BarlowCondensed-Bold.ttf`, `BarlowCondensed-ExtraBold.ttf` | Tight vertical Swiss-poster `GRIDUCTIVE` wordmark in the top header |
| **Editorial Serif** | **Playfair Display** | `PlayfairDisplay-Medium.ttf`, `PlayfairDisplay-SemiBold.ttf` | High-contrast editorial character names in Inspector & hero modal headings |
| **UI Geometric Sans** | **Space Grotesk** | `SpaceGrotesk-Medium.ttf`, `SpaceGrotesk-Bold.ttf` | Primary buttons (`AUTO SOLVE`, `INNOCENT`, `CRIMINAL`), card character names, controls |
| **Technical Monospace** | **JetBrains Mono** | `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Medium.ttf`, `JetBrainsMono-Bold.ttf` | Coordinates (`A1`..`D4`), formatted clues, tabular telemetry, keycap badges, refusal logs |

### 3.3 Font Packaging & Fallback Rule (Pygame)

- Static `.ttf` files live in `Source/griductive/gui/assets/fonts/` and are resolved relative to `theme.py` (`Path(__file__).resolve().parent / "assets" / "fonts"`).
- Expose a centralized font loader helper in `theme.py` (with caching by `(filename, size)`) and automatic graceful fallback to `pygame.font.SysFont("consolas,dejavusansmono", size)` / `pygame.font.SysFont("segoeui,arial", size)` if font files are unavailable in headless CI/test environments.

---

## 4. Layout Architecture & Visual Motifs

The `1100 × 760` window preserves the exact functional regions documented in `docs/gui-structure.md`, upgrading geometry from soft rounded cards (`8px` radius) to **crisp industrial geometry (`0px–3px` radius)** framed by subtle technical markers.

```text
+---------------------------------------------------------------------------------+
| +                                                                             + |
|  GRIDUCTIVE // SOLVER  [■] 4x4   |  [L] LOAD  [R] RESTART  [H] HINT  [A AUTO]  |
|  -----------------------------------------------------------------------------  |
|  > TELEMETRY / HINT TICKER: "HINT: CELL B2 IS FORCED -> CRIMINAL"               |
+-------------------------------------------------------+-------------------------+
|       A            B            C            D        |  DOSSIER // INSPECTOR   |
|    +---------------------------------------------+    |  [SOLVED]     [ 04/16 ] |
|  1 | [A1 INNOCENT] [B1 UNSOLVED] ...             |    |  [REMAINING]  [ 12    ] |
|    |  ALICE         BOB                          |    |  ---------------------  |
|    |  ENGINEER      DOCTOR                       |    |  CELL B2 // CLASSIFIED  |
|  2 |  FACT:         +  [FACE DOWN]  +            |    |  Bob                    |
|    |  B1 != C1                                   |    |  DOCTOR                 |
|    |                                             |    |  ---------------------  |
|  3 |   ┌───────┐    [Cyan Clue Region Outline]   |    |  SUBMIT VERDICT         |
|    |   │Reticle│                                 |    |  [I INNOCENT][C CRIM.]  |
|  4 |   └───────┘                                 |    |  ---------------------  |
|    +---------------------------------------------+    |  [!] NOT PROVABLE       |
|                                                       |  Clues do not force...  |
+-------------------------------------------------------+-------------------------+
| [LMB] Select  [I] Innocent  [C] Criminal  [H] Hint  [A] Auto Solve   [Esc] Quit |
+---------------------------------------------------------------------------------+
```

### Signature Procedural Motifs (Drawn Directly with `pygame.draw`)

All visual flourishes are lightweight procedural primitives requiring **zero external bitmap sprites**:

1. **Corner Registration Crosshairs (`+`)**: Four `12×12 px` thin `1px` crosshairs in `COLOR_GRID_CROSSHAIR` (`#222630`) inset `14px` from the four corners of the window and major panels.
2. **4-Corner Selection Reticle (`┌ ┐ / └ ┘`)**: Four crisp L-shaped brackets (`arm = 10px`, `thickness = 2px`, `#F4F5F7` with `1px #0B0C0E` outer halo) snapping tightly around the selected board cell (and optionally active buttons).
3. **Keycap Hint Badges**: Compact `16×16 px` (`2px` radius) inverted squares embedded directly inside button labels and the bottom utility bar (e.g., black keycap with Acid Lime `A` on light buttons, or stark white keycap with black `I` on dark buttons).
4. **Diagonal Matte Stripes**: Low-contrast `45°` stripes (`#14171F` over `#0C0E12`, `16px` stride) rendered along the right wing of full-width modal banners (Victory / Confirm Restart / Exit) and inside `NOT_PROVABLE` amber refusal headers.
5. **Pixel-Matrix Activity Glyph**: A `7×7` procedural grid of `3×3 px` squares (`1px` gap) in muted slate `#4E5566` with 2–4 stepped pulsing **Acid Lime `#C8FF00`** pixels displayed in the header while `AUTO SOLVE` runs.

---

## 5. UI Component Specifications

### 5.1 Header & `ControlsBar` (`controls.py`)

- **Geometry:** Top bar `Rect(0, 0, 1100, 74)`, background `#0F1115`, bottom `1px` hairline `#262A34`.
- **Left Identity Cluster:**
  - Bold condensed/tech wordmark: `GRIDUCTIVE` in `#ECEEF2` + `// SOLVER` in `#636A7B`.
  - Live `6×6 px` Acid Lime square status pip + compact monospace metadata pill (e.g., `3×3 GRID // KB_01`).
- **Right Action Controls (Height `34px`, `2px` corner radius, `8px` gap):**
  - **`LOAD [L]`** & **`RESTART [R]`**: Secondary matte slate (`#1A1D25`, `1px` border `#2E3442`, white text). Hover inverts border to `#ECEEF2` and lightens surface to `#242834`.
  - **`HINT [H]`**: Tactical outlined cyan-tinted control (`#121E26` fill, `1px` border `#38BDF8`, text `#38BDF8`). Hover fills solid `#38BDF8` with dark ink `#0B0C0E`.
  - **`AUTO SOLVE [A]` (Hero CTA):**
    - *Idle:* Solid **Acid Lime `#C8FF00`** fill, bold uppercase `#0B0C0E` text, dark square keycap `[A]`. Hover brightens to `#DBFF52`.
    - *Active (`is_solving=True`):* Flips to obsidian fill `#12141A` with `1px` pulsing Acid Lime border, Acid Lime label `SOLVING...`, and the animated **pixel-matrix glyph** inline.
- **Telemetry / Hint Strip:** Lower `22px` band along the bottom of the header (`#0B0C0E`) rendering monospace status logs (`> HINT: B2 FORCED [CRIMINAL]`) with an Acid Lime or Cyan leading chevron (`>`).

### 5.2 Tactical Board & Character Cards (`board.py`)

- **Axis Headers (`A, B, C...` and `1, 2, 3...`):**
  - Technical Monospace `12px` Bold in `#A7AEBD`, paired with tiny `4px` axis tick marks aligned to card centers.
  - Column & row headers matching the **currently selected cell** highlight in stark white `#ECEEF2` (or Acid Lime `#C8FF00`) for rapid spatial orientation.
- **Card Geometry:**
  - Crisp `2px` corner radius (`CARD_CORNER_RADIUS = 2`), `8px` gutter (`CARD_PADDING = 8`), `1px` border.
- **Card State A — Face-Down (`UNSOLVED`):**
  - Body: `#151820`, border `#262A34`.
  - Background motif: Centered low-contrast `+` crosshair watermark (`#1E222D`) inside the recessed `[ CLASSIFIED ]` slot.
  - Top bar (`18–22px`): Left coordinate badge `B2` in monospace `#A7AEBD`; right tag `[?]` in `#636A7B`.
  - Identity strip: Left framed procedural geometric portrait (`56×56` on 3×3, `42×42` on 4×4, `30×30` on 5×5, neutral `#262A34` frame, derived solely from public `CellInfo.name`) beside vertically centered Character Name (UI Sans Bold `#ECEEF2`) and uppercase Profession (Monospace `#636A7B`).
  - Bottom footer box: `1px` recessed slot `#101218` with centered monospace label `[ CLASSIFIED ]`.
- **Card State B — Face-Up (`REVEALED` — `INNOCENT` or `CRIMINAL`):**
  - Body: `#171A22`, outer border `1px` in tinted semantic color (`#00E676` or `#FF2A42` at 60% intensity).
  - **Top Semantic Header Band (`18–22px` solid fill — inspired by Marathon's inventory tooltip header):**
    - `INNOCENT`: Solid Signal Mint `#00E676` bar with pitch-black `#0B0C0E` coordinate (`A1`) left and `✓ INNOCENT` right.
    - `CRIMINAL`: Solid Signal Crimson `#FF2A42` bar with stark white `#FFFFFF` coordinate (`C3`) left and `✕ CRIMINAL` right.
  - Identity strip: Semantic-bordered procedural geometric portrait beside vertically centered Character Name (`#ECEEF2`) + uppercase Profession (`#A7AEBD`), separated by a `1px` `#262A34` hairline.
  - **Clue Readout Area (`format_clue_text`):**
    - Recessed dark terminal inset (`#101218`) displaying crisp monospace lines.
    - Operator header line (`FACT:`, `EXACTLY 2`, `SAME STATUS:`, `DIFFERENT:`) colored in **Electric Cyan `#38BDF8`**; cell coordinates & detail values in stark `#ECEEF2`.
- **Card Overlays (Highlights & Selection):**
  - **Clue Source Indicator:** When a revealed card's clue is active, draw a `4×4 px` Acid Lime square pip in the top-right corner of its clue box.
  - **Referenced `Clue.region_cells`:** Draw a `2px` **Electric Cyan `#38BDF8`** inner/outer perimeter frame, a translucent wash `(56, 189, 248, 32)`, and a tiny `4px` cyan corner dot on every cell in `Clue.region_cells`.
  - **Hinted Forced Cell:** Draw a pulsing **Acid Lime `#C8FF00`** bracket outline with a compact top-right chip `FORCED`.
  - **Selected Cell:** Draw the signature stark white **4-corner bracket reticle (`┌ ┐ / └ ┘`)** overlapping the card bounds by `2px`.

### 5.3 Side Telemetry & `VerdictPanel` (`verdict_panel.py` + `app.py`)

Styled as a floating **Obsidian Inspector Card** (`Rect(800, 88, 270, 628)`, fill `#101218`, border `1px #262A34`, corner registration ticks):

1. **Telemetry Split-Rows (Top Section — inspired by Marathon's System Setup rows):**
   - Two-tone horizontal strips (`24px` height, `4px` vertical gap):
     - Left `65%`: Matte dark `#1A1D25` with uppercase monospace label (`SOLVED`, `UNSOLVED`, `CLUES`).
     - Right `35%`: Cool technical silver `#B8BDC7` with pitch-black `#0B0C0E` tabular number (`04 / 16`, `12`, `04`).
2. **Selected Dossier Inspector:**
   - Micro-eyebrow: `TARGET // CELL B2` in Electric Cyan `#38BDF8` (or muted slate if none selected).
   - Character Name in **Editorial Serif `24px`** (`Bob`) for dramatic contrast, followed by uppercase tracked monospace profession (`DOCTOR`), paired with a crisp top-right **`62×62 px` procedural geometric dossier portrait** (framed in neutral slate when unsolved, or Signal Mint / Signal Crimson once proved).
   - Status pill showing current **public** status only (`UNSOLVED`, `INNOCENT`, or `CRIMINAL`).
3. **Adjacent Dual Verdict Action Bar (inspired by Marathon's `NEXT | BACK` split bar):**
   - Full-width split pair (`height 44px`, `4px` center gap, `2px` radius):
     - **Left — `[I] INNOCENT`:** Rest fill `#0D261A` with `1px` Signal Mint `#00E676` border and mint text; Hover inverts to solid `#00E676` with `#0B0C0E` ink.
     - **Right — `[C] CRIMINAL`:** Rest fill `#2D0E14` with `1px` Signal Crimson `#FF2A42` border and crimson text; Hover inverts to solid `#FF2A42` with `#FFFFFF` ink.
   - **Disabled State** (when selected card is already proved or no card selected): Flat `#171A22` fill, `1px #232732` border, muted `#4D5363` text.
4. **`VerdictFeedback` Terminal Log Card:**
   - Sharp `2px` container with a **solid `22px` colored status header strip** + pitch-black `#0D0E12` message body:
     - **`ACCEPTED`:** Signal Mint `#00E676` header (`[✓] VERDICT ACCEPTED`), dark body summarizing proved entity and newly unlocked clue.
     - **`NOT_PROVABLE`:** Hazard Amber `#FFB800` header (`[!] REFUSAL: NOT PROVABLE`) with subtle diagonal amber hatch accent; explains clearly that current clues do not logically force this verdict (speculative guess rejected).
     - **`CONTRADICTED`:** Signal Crimson `#FF2A42` header (`[✕] REFUSAL: CONTRADICTED`); explains clearly that this verdict directly contradicts the active knowledge base.

### 5.4 Bottom Utility Bar & Full-Width Modal Banners

- **Bottom Utility Bar (`Rect(0, 728, 1100, 32)`):**
  - Fill `#0D0E12`, top `1px` hairline `#262A34`.
  - Left-to-right shortcut chips using inverted keycaps: `[LMB] Select`, `[ARROWS] Move`, `[I] Innocent`, `[C] Criminal`, `[H] Hint`, `[A] Auto Solve`, `[R] Restart`, `[Esc] Pause`.
  - Right-aligned build/engine mode tag (`DPLL // BOUNDARY-4`).
- **Full-Width Banner Overlay (`overlays.py` — Puzzle Solved / Load Picker / Pause Menu / Confirm Exit / Confirm Restart — inspired by Marathon's `EXIT TO DESKTOP` modal):**
  - Dimmed backdrop `(8, 9, 12, 200)` covering the full viewport.
  - Full-width horizontal `#0B0C0E` band (`height 220px` for standard banners; `276px` for `GAME PAUSED`; `292px` for the interactive `LOAD PUZZLE` archive picker) with a `4px` semantic left accent rail (Signal Mint / Electric Cyan / Acid Lime / Hazard Amber / Signal Crimson), subtle `45°` matte diagonal stripes (`#14171F`) + technical status stamp along the right third, and top & bottom `1px` hairlines (`#2A2F3D`).
  - Left-aligned large Tech Display (`Oxanium Bold`) headline (`PUZZLE SOLVED`, `LOAD PUZZLE`, `GAME PAUSED`, `EXIT TO DESKTOP`, `RESTART PUZZLE`), two-tone silver completion telemetry chips (`BOARD`, `STEPS`, `TIME`, `CLUES`), reticle-highlighted archive list, or the 3-option tactical Pause stack (`01 | CONTINUE [Esc]`, `02 | PUZZLE SELECTOR [P]`, `03 | MAIN MENU [M]`), plus adjacent inverted dual buttons on standard modals.

### 5.5 Start Menu Screen (`menu.py`)

Displayed on game launch (`show_start_menu=True`) inside the same `1100 × 760` Graphic Realism viewport with strict Boundary 4 isolation (zero puzzle truth leaked):

- **Top Status Strip (`Rect(0, 0, 1100, 48)`):** Matte `#0F1115` bar with `1px` `#262A34` bottom hairline, left `6×6` breathing Acid Lime live pip + `GRIDUCTIVE // TERMINAL | BOOT SEQUENCE`, and right `7×7` Acid Lime pixel-matrix heartbeat (`120 ms` clock) beside `SYSTEM READY`.
- **Left Editorial & Command Stage (`700px` wide):**
  - Corner `+` registration crosshairs and a `3px` vertical Acid Lime accent bar anchoring the typographic stack: Electric Cyan `DEDUCTION SYSTEM // DPLL-SAT` eyebrow, towering `92px` `Barlow Condensed ExtraBold` `GRIDUCTIVE` wordmark, `Oxanium Bold` `SOLVER // FORMAL LOGIC PROOF ENGINE` strip, `Playfair Display` `26px` Editorial Serif subtitle (`Deduction Without Guesswork.`), and concise monospace rules copy.
  - **Command Buttons (`380 × 56 px`, `14px` gap, `2px` radius, `120 ms` 4-corner bracket reticle lock-on snap, fixed `4px` tactical rail, stationary typographic alignment unified with keyboard navigation without push-out shift, press recoil, and `180 ms` click confirm perimeter pulse):**
    - **`01 | START [Enter]` (Hero CTA):** Solid **Acid Lime `#C8FF00`** (brightening to `#DBFF52` on hover) when focused, or Stark White `#ECEEF2` with a `4px` Acid Lime left rail when unfocused; pitch-black `#0B0C0E` ink and inverted dark `[Enter]` keycap.
    - **`02 | EXIT [Esc]` (Tactical Secondary):** Matte elevated slate `#1A1D25` at rest; transitions over `70 ms` to tinted crimson `#2D0E14` with `1px` **Signal Crimson `#FF2A42`** border, crimson left rail, crimson `[Esc]` keycap (hover flash sheen disabled for a clean matte aesthetic) when focused or hovered.
- **Right Architectural Wing (`400px` wide — Minimalist Redesign):**
  - Clipped `45°` matte diagonal stripes (`#14171F` over `#0C0E12`, `16px → 0px` intro slide) with generous breathing space framing a minimalist floating Obsidian Focal Card (`304 × 452 px`, `#101218`, `1px #262A34` border, `28px` internal Swiss-grid padding, subtle corner `+` ticks):
    - Minimal `LOGIC MATRIX` header with breathing `4×4` Acid Lime pip and grid size tag (`3x3` / `NxN`) — no redundant nested divider bar.
    - Borderless minimalist `3×3` architectural grid (`248 × 248 px`, `13px` gutters, aligned flush to the `28px` column): calm matte obsidian tiles with centered `2×2` micro-dots, restrained `2px` top edge bars + geometric check/cross markers on two reference tiles, and a calm `2.4 s` ambient deduction patrol where a crisp `1px` 4-corner white reticle glides between tiles with a `160 ms` Electric Cyan optical scanline sweep and `3×3` Acid Lime lock-on pip.
    - Airy 2-column Swiss typographic footer (`ARCHIVE` | `BOARD`) separated by a single `1px` horizontal & vertical hairline (zero heavy silver bricks) above a quiet `STANDBY` / `DPLL-SAT` status line.
- **Bottom Utility Bar (`Rect(0, 728, 1100, 32)`):** Matches the in-game footer with inverted keycaps `[ARROWS] Navigate`, `[Enter] Confirm`, `[LMB] Select`, `[Esc] Exit`, and right-aligned `DPLL // BOUNDARY-4`.
- **Menu-Only Ambient BGM (`audio/__init__.py`):** Plays `Everything Is Here It Can Be Said That Nothing Is Here Too.mp3` (`Source/griductive/gui/audio/music/`) strictly once per app launch (`loops=0`, volume `0.40`, `600 ms` fade-in) strictly while `screen_mode == "menu"`, smoothly fading out (`350 ms`) upon entering the Puzzle Selector or Gameplay, not replaying upon returning to the Main Menu in the same session, and degrading silently in headless/no-audio environments.

### 5.6 Puzzle Selector Screen (`puzzle_selector.py`)

Shown after selecting `START` on the Main Menu, listing all ADR-003 JSON puzzles discovered in `Source/griductive/core/puzzles/`:

- **Top Status Strip (`48px`):** Breathing Electric Cyan live pip (`1.8 s` sine loop) + `GRIDUCTIVE // ARCHIVE | PUZZLE SELECTOR` left, `7×7` pixel loader + `NN SECTORS INDEXED` right.
- **Left Sector Archive Stage (`700px` wide):** Electric Cyan eyebrow (`SYSTEM // SECTOR ARCHIVE`), `Oxanium Bold 34px` `SELECT PUZZLE`, Editorial Serif subtitle with progressive hairline expansion (`width: 0 -> 42px`), up to 5 scrollable sector rows (`62px` height) entering via staggered cascade (`-20px -> 0px`), size badges (`3x3` / `4x4`), smooth `70 ms` per-row hover blends, pointer press recoil, and an animated `120 ms` 4-corner white selection reticle, above Hero Acid Lime `DEPLOY [Enter]` (with `180 ms` expanding confirm pulse) and Charcoal `BACK [Esc]` controls.
- **Right Architectural Wing (`400px` wide):** Clipped `45°` matte diagonal stripes framing an Obsidian Telemetry Card (`SECTOR // TELEMETRY`) containing a dynamic neutral `N×N` wireframe grid preview with `160 ms` optical Electric Cyan scanline sweep on sector change, `3.0 s` ambient radar ping (strictly Boundary 4 — zero puzzle truth leaked), and four two-tone silver split-rows (`SECTOR`, `BOARD SIZE`, `ENTITIES`, `STATUS`) with `120 ms` flash sheen.
- **Bottom Utility Bar (`32px`):** Inverted keycaps `[ARROWS] Browse`, `[Enter] Deploy`, `[LMB] Select`, `[Esc] Back`, breathing status pip, and `DPLL // BOUNDARY-4`.

---

## 6. Motion & Animation System (60 FPS Pygame Spec)

Marathon's motion language is **digital-optical and mechanical**: fast ease-out snaps, crisp linear scanlines, quantized pixel pulses, and **zero bouncy spring wobble**. Every animation below is lightweight and deterministic at `60 FPS`.

### 6.1 Easing Primitives

- **`ease_out_expo(t)`:** `1.0 if t >= 1.0 else 1.0 - 2 ** (-10 * t)` — crisp lock-on snaps (reticle movement, modal slide-in).
- **`ease_out_cubic(t)`:** `1.0 - (1.0 - t) ** 3` — smooth controlled deceleration (card flip scale, highlight fade, transition curtain Enter slide-in).
- **`ease_in_out_cubic(t)`:** `4 * t ** 3` (`t < 0.5`) / `1 - (-2 * t + 2) ** 3 / 2` (`t >= 0.5`) — smooth departure from stationary Hold and clean Exit slide-out without bounce.
- **`quantized_step(t, steps)`:** `int(t * steps) / steps` — intentional retro-industrial stepped cadence (pixel-matrix loader, status blink).

### 6.2 Animation Catalog & Timing Budgets

| Animation | Trigger | Duration (60 FPS) | Visual Mechanics in Pygame |
| :--- | :--- | :--- | :--- |
| **1. Card Reveal Flip** | `ACCEPTED` verdict or `Auto Solve` step diffs `state.revealed` | `260 ms` (~16 frames) | Horizontal scale squeeze (`flip_scale(t)`: smooth quadratic compression `1.0 → 0.0` over `0.0..0.5`, then `ease_out_cubic` unfold `0.0 → 1.0` over `0.5..1.0`) around card center. At `t = 0.5`, swap from face-down to face-up and render a **2-frame vertical `3px` stark white / Acid Lime optical flash seam** at the card centerline. |
| **2. Reticle Lock-On Snap** | Clicking a new board cell or pressing arrow keys | `120 ms` (~7 frames) | The 4-corner bracket reticle `(x, y, w, h)` interpolates via `ease_out_expo` from the previous cell rect to the new cell rect while contracting inward from `+6px` overshoot padding to `+2px` locked snugness (initial selection from `None` locks immediately at `+2px`). |
| **3. Clue Region Scan-In** | Selecting a revealed card with `Clue.region_cells` | `160 ms` entry + `1.8 s` loop | Crisp `1px` outer cyan frame appears immediately while a `1px` horizontal cyan scanline sweeps top-to-bottom across each highlighted cell, painting the translucent cyan wash and inner border fade `0 → 255` behind it. Idle state gently breathes border alpha between `185` and `255` (`sin` wave). |
| **4. Accepted Proof Pulse** | `Verdict.ACCEPTED` | `200 ms` (~12 frames) | `1px` Signal Mint perimeter ring expands `0 → 6px` outward from the proved card while fading `255 → 0`, synchronized with the start of the Card Reveal Flip. |
| **5. Refusal — `NOT_PROVABLE`** | `Verdict.NOT_PROVABLE` | `220 ms` (~13 frames) | Subtle Hazard Amber border flash (`255 → 140 → 255`) on the feedback card and selected cell — **no shake**, visually distinguishing "insufficient proof" from a hard logical error. |
| **6. Refusal — `CONTRADICTED`** | `Verdict.CONTRADICTED` | `240 ms` (~14 frames) | Damped horizontal micro-shake (`dx = sin(t * 6π) * 5 * (1 - t)`) applied to the `VerdictFeedback` card + a brief `140 ms` Signal Crimson flash on the selected card border. |
| **7. Auto Solve Pixel Matrix** | `is_auto_solving == True` | Continuous (`120 ms` tick) | Procedural `7×7` pixel-matrix emblem in the header updates on a quantized `120 ms` step clock, shifting 3 Acid Lime `#C8FF00` pixels through a deterministic geometric pattern (resembling a tactical processor heartbeat). |
| **8. Button Focus / Hover / Click** | Key nav / mouse hover / press / click | `70 ms` focus/hover + `180 ms` pulse | Unified focus/hover color styling, fixed `4px` tactical rail, stationary typographic alignment (push-out shift disabled to match keyboard navigation), `1px` inward press recoil with `0px` tightened reticle on pointer down, and an expanding `0 → 8px` semantic perimeter pulse (`180 ms`) on click/Enter confirm. |
| **9. Modal Banner Wipe** | Puzzle Solved / Load / Pause / Confirm | `180 ms` (~11 frames) | Horizontal obsidian band unfolds vertically from center (`height 0 → target` via `ease_out_expo`) while diagonal stripes slide in `16px`. |
| **10. Scene Transitions** | Menu ↔ Selector ↔ Gameplay | `450 ms` (`180 ms` Enter + `90 ms` Hold + `180 ms` Exit, configurable) | Unified 3-phase full-screen `slide_curtain` engine (`transitions.py`, `DEFAULT_TRANSITION_CONFIG`, plus `none` instant mode): (1) **Enter:** rigid full-screen matte obsidian `#0B0C0E` panel with `3px` Acid Lime edge rails, corner `+` crosshairs, and centered `GRIDUCTIVE // TRANSFER` + `7×7` pixel-matrix emblem slides in (`ease_out_cubic`, `-W → 0`) until covering 100% of the viewport; (2) **Hold:** stays locked at `offset_x = 0` while the target scene / puzzle loads and initializes underneath (optionally waiting on `is_ready`); (3) **Exit:** once loading completes, the same full-screen panel continues sliding out in the same direction (`ease_in_out_cubic`, `0 → +W`) to reveal the newly settled live scene. |
| **11. Start Menu Sequential Reveal & Ambient Patrol** | Once per app launch / idle | `2.4 s` per-launch sequential intro + `2.4 s` patrol loop | Slow, strictly sequential non-overlapping reveal (`ease_out_cubic`), tracked in memory (`intro_seen`) so it plays **once per game launch** and never replays when returning to Main Menu during the same session (replaying freshly on the next launch): (1) **Title (`0.00–0.30`):** top bar & Acid Lime rail settle while `DEDUCTION SYSTEM // DPLL-SAT`, `GRIDUCTIVE` (soft-feathered left-to-right progressive reveal), and `SOLVER // FORMAL LOGIC PROOF ENGINE` complete; (2) **Subheading (`0.33–0.56`):** horizontal divider sweeps left-to-right, then `Deduction Without Guesswork.` and rules copy glide cleanly into view; (3) **Buttons (`0.59–0.83`):** `01 | START` (`0.61–0.72`) then `02 | EXIT` (`0.72–0.83`) enter sequentially from top to bottom (`-18px → 0`, fade-in) followed by gentle reticle lock-on; (4) **Periphery (`0.84–1.00`):** right-wing `LOGIC MATRIX` card and footer settle calmly. Idle state runs a `2.4 s` minimalist 3×3 deduction patrol with `160 ms` Electric Cyan scanline and `1.8 s` status pip breathing. |
| **12. Puzzle Selector Cascade & Optical Scanline** | Selector entry / Sector change / Deploy | `180 ms` intro + `160 ms` scanline + `180 ms` pulse | Staggered cascade entrance (`sub_progress`, `-20px -> 0px` per row), progressive Cyan hairline expansion (`0 -> 42px`), `160 ms` optical Electric Cyan scanline sweep (`CLUE_SCAN_DURATION_S`) across the `N×N` wireframe and `120 ms` telemetry flash upon switching sectors, `70 ms` per-row hover blends, pointer press recoil with `0px` tightened reticle, `180 ms` expanding confirm pulse on DEPLOY/BACK, and `3.0 s` calm ambient wireframe radar sweep with `1.8 s` breathing status pips. |
| **13. Tactical Board Deployment Cascade** | Gameplay entry / Sector load / Restart | `450 ms` (~27 frames @ 60 FPS) | Staggered diagonal wave cascade (`card_cascade_window`, Manhattan distance `(row + col)`): each card drops `-18px → 0px` with `ease_out_cubic` and alpha fade `0 → 255`. Unrevealed cards assemble cleanly with centered `+` crosshairs and `[ CLASSIFIED ]` footer (Boundary 4 — zero hidden leaks), while revealed cards lock in with semantic color headers and procedural portraits. Simultaneously, an optical Electric Cyan `1px` scanline sweeps across grid bounds (`160 ms`), followed by a `120 ms` stark white 4-corner reticle lock-on snap (`+6px → +2px`) on the active cell, accompanied by a synchronized `-16px → 0px` slide-down of the top Header and `+32px → 0px` slide-in of the right Obsidian Dossier Inspector. |

### 6.3 Determinism & Test Compatibility

- All easing curves, timing budgets, and effect curves live in `Source/griductive/gui/fx.py` with zero wall-clock dependencies; every component advances via explicit `update_animations(dt)` calls and respects `finish_animations()` so existing unit tests (`tests/test_gui_card_reveal.py`, `tests/test_gui_board.py`, `tests/test_gui_fx_animations.py`) remain 100% deterministic and fast.
- Card flips continue to use the **single reveal path** (ADR-009): animations trigger strictly by diffing `PublicState.revealed`.

---

## 7. Implementation Status (Synced with Codebase)

All six phases of this design system are implemented and verified in `Source/griductive/gui/`:

1. **Assets & Tokens (`theme.py`):**
   - Wired all 11 bundled `.ttf` fonts in `Source/griductive/gui/assets/fonts/` via cached `load_font(role, size)` with `SysFont` fallback.
   - Applied Graphic Realism color tokens and `CARD_CORNER_RADIUS = 2` in `Source/griductive/gui/theme.py`.
2. **Procedural Primitives, Avatars & Motion (`primitives.py`, `avatar.py`, `fx.py`):**
   - Draw helpers: `draw_reticle()`, `draw_crosshairs()`, `draw_keycap()`, `draw_diagonal_stripes()`, `draw_pixel_loader()`.
   - Procedural gender-aware character portraits (`avatar.py`): `GenderPredictor` (`gender-guesser` with configurable fallbacks), deterministic `AvatarProfile` trait seeding from `theme.py` tokens, and `2×` supersampled geometric `AvatarRenderer` with bounded LRU caching.
   - Deterministic 60 FPS easing, interpolation, flash seam, shake, pulse, and breathing curves in `Source/griductive/gui/fx.py`.
3. **Component Architecture (`menu.py`, `puzzle_selector.py`, `transitions.py`, `controls.py`, `board.py`, `verdict_panel.py`, `overlays.py`, `app.py`):**
   - `menu.py` & `audio/__init__.py`: Full-viewport Graphic Realism Start Menu with `DEDUCTION SYSTEM // DPLL-SAT` eyebrow, Swiss-poster `GRIDUCTIVE // SOLVER` identity, Editorial Serif subtitle, `START` (Acid Lime CTA) & `EXIT` (crimson-accented control) with once-per-launch `2.4 s` strictly sequential reveal (Title L→R → Subheading → `START`/`EXIT` Top→Bottom → Periphery), single-play menu BGM (`Everything Is Here It Can Be Said That Nothing Is Here Too.mp3`, `loops=0`, single play per app launch), `120 ms` reticle lock-on snap, `70 ms` hover blend, unified stationary button geometry (matching keyboard navigation), tactile press recoil & `180 ms` click confirm pulse, and a minimalist right-wing Obsidian logic-matrix focal card with `2.4 s` ambient deduction patrol.
   - `puzzle_selector.py`: Full-viewport Puzzle Archive Selector browsing ADR-003 JSON puzzles from `Source/griductive/core/puzzles/` with `DEPLOY`/`BACK` controls, once-per-launch `450 ms` staggered cascade entrance with alpha fade and slide, progressive cyan hairline, `120 ms` reticle snap, `160 ms` optical cyan scanline sweep across the wireframe preview on sector change, `70 ms` per-row hover blends, pointer press recoil, `180 ms` deploy/back confirm pulse, `1.8 s` breathing status pips, and `3.0 s` ambient wireframe radar sweep.
   - `transitions.py`: Unified 3-phase full-screen `slide_curtain` (`Enter → Hold → Exit`) scene transition engine (plus `none`) driving identical transitions across `menu ↔ selector ↔ game` and Pause navigation, with contextual sector deployment titling (`GRIDUCTIVE // SECTOR DEPLOYMENT`).
   - `controls.py`: Acid Lime `AUTO SOLVE` CTA, tactical `HINT`, inverted keycaps, quantized `120 ms` pixel-matrix loader, bottom header ticker.
   - `board.py`: Top semantic color bands on revealed cards, face-down `+` crosshair slots, `120 ms` reticle lock-on snap, `160 ms` cyan scan-in for `Clue.region_cells`, `260 ms` card flip with midpoint optical flash seam and `200 ms` proof pulse, plus `450 ms` tactical diagonal wave cascade entrance with optical Electric Cyan scanline sweep and smooth reticle lock-on.
   - `verdict_panel.py` & `app.py`: Split silver telemetry rows, Editorial Serif character title, adjacent dual verdict buttons, distinct `NOT_PROVABLE` vs `CONTRADICTED` feedback animations, Arrow/`Shift+WASD` grid navigation, bottom utility bar, and synchronized `-16px → 0px` header slide-down + `+32px → 0px` side panel slide-in on game entrance.
   - `overlays.py`: Full-width `180 ms` unfolding banners for `PUZZLE SOLVED`, `LOAD PUZZLE` archive picker, `GAME PAUSED` (`Continue` / `Puzzle Selector` / `Main Menu`), `EXIT TO DESKTOP`, and `RESTART PUZZLE`.
4. **Sync & Verification (Mandatory per `AGENTS.md`):**
   - `docs/gui-structure.md` and `DESIGN.md` updated in sync with implementation.
   - Verified with `pytest -q`, `ruff check .`, and `python tools/verify_submission.py .`.
