# Credits and provenance

Every puzzle in `Source/griductive/core/puzzles/` (including `campaign/`) states where it came from
here. **A puzzle with no row in these tables is not committed.**

## The game

Griductive is a daily grid-deduction puzzle by **Knotwise Games**, designed by **Shawn Liu**.

- Play: <https://knotwise.games/games/griductive>
- Rules: <https://knotwise.games/games/griductive/how-to-play>
- Both accessed 2026-11-07, from the links embedded in the project PDF.

The rules we implement are the course's adaptation in `AI - Project 2.pdf` §2, which the assignment
states is adapted from the original. No licence is claimed over the original game. Our puzzles are
ours; the mechanics are the assignment's.

## Provenance policy

1. **Every puzzle file carries an `id` and a row in the table below**, naming its author.
2. **A puzzle is committed only after it loads and the agent solves it.** An unsolvable board,
   measured as `UNSOLVABLE` for every configuration, would read as a result about the solver rather
   than about the puzzle. That is the one mistake this benchmark cannot afford.
3. **No puzzle carries a derived or cached field** (Boundary 6). If a value can be computed from the
   grid, it is not stored.
4. **Valid means exactly one complete assignment** (§2.2), enforced by the uniqueness check, not by
   inspection.

## The benchmark set

Filled by D as the set lands. Same set for every comparison in §4.5.

| ID | Size | Source | Checked | Notes |
|---|---|---|---|---|
| `bench_3x3_01` | 3×3 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Balanced mix of binary and counting clues; 2 face-up cards |
| `bench_3x3_02` | 3×3 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Counting-heavy regions (`exactly`, `at_least`, `at_most`); 2 face-up cards |
| `bench_3x3_03` | 3×3 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Sparse start (1 face-up card), binary + counting deduction chain |
| `bench_4x4_01` | 4×4 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Balanced 16-cell deduction across rows, columns, neighbors, explicit cells |
| `bench_4x4_02` | 4×4 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Counting-heavy 4×4 board; 3 face-up cards |
| `bench_4x4_03` | 4×4 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | Deep 14-step deduction chain; 2 face-up cards |
| `bench_5x5_stress` | 5×5 | Authored by Role D (`Alexvuong2006`) | 2026-11-20 | 25-cell counting stress case; 3 face-up cards |

## GUI campaign puzzles

Interactive campaign puzzles in `Source/griductive/core/puzzles/campaign/`, separate from the fixed §4.5 benchmark set above.

| ID | Size | Source | Checked | Notes |
|---|---|---|---|---|
| `sector_alpha_3x3` | 3×3 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Starter chain; 1 face-up card |
| `sector_beta_3x3` | 3×3 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Neighbor & counting deductions |
| `sector_gamma_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Full 6-template grammar & all 4 region types |
| `sector_delta_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Cross-region tactical board |
| `sector_epsilon_3x3` | 3×3 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Row/col counting and same/different constraints |
| `sector_zeta_3x3` | 3×3 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Neighbor & counting deductions with corner reveal |
| `sector_eta_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Perimeter loop investigation |
| `sector_theta_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Dual-center convergence and row counting |
| `sector_iota_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-11-20 | Dense diagonal cipher and neighbor web |
| `sector_nu_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-12-14 | Two regional `count_compare` row-vs-column clues mixed with `exactly`/`at_least`/`at_most` counting |
| `sector_xi_4x4` | 4×4 | Authored by Role B/GUI (`zetomis`) | 2026-12-14 | Introduces `compound` extension (guarded counting branches) |
| `sector_omicron_5x5` | 5×5 | Authored by Role B/GUI (`zetomis`) | 2026-12-14 | Mixed 5×5 using all 6 core templates plus `count_compare` and `compound` |

## What "checked" means, and what it does not

Checked means: the file loads through the loader's validation rules, the agent solves it, and the
uniqueness check reports unique. It does **not** mean the puzzle is interesting, well-balanced, or
comparable in difficulty to another. Difficulty claims need a measurement, and the report says which
one.

## Adding a puzzle

1. Write it in the frozen schema (see ADR-003 for the spellings).
2. Load it. A validation error means the file is wrong, not the loader.
3. Run the agent over it and the uniqueness check on it. Both must pass before it is committed.
4. Add its row above, with the author and the date checked.
