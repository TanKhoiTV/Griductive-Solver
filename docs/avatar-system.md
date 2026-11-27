# Procedural Character Avatar System

This document describes the reusable gender-aware character avatar module at
`Source/griductive/gui/avatar.py`, integrated into `BoardRenderer` (3×3, 4×4, and 5×5 cards)
and `VerdictPanel` (Selected Dossier Inspector).

---

## 1. Overview & Architecture

The avatar pipeline has three decoupled stages, adhering strictly to **Boundary 4** (avatars
are derived solely from public character names, never hidden statuses or unrevealed clues):

1. **Gender Prediction (`GenderPredictor`, `predict_gender`)**
   - Uses [`gender-guesser`](https://pypi.org/project/gender-guesser/) (`Detector(case_sensitive=False)`),
     lazy-loaded once as a module singleton so the 40k+ name dictionary is never reloaded per call.
   - Normalizes raw display names via `extract_first_name()` before lookup.
   - Maps raw labels (`male`, `mostly_male`, `female`, `mostly_female`, `andy`, `unknown`)
     to normalized `Gender = Literal["male", "female", "neutral"]`.
2. **Deterministic Trait Generation (`generate_avatar_profile` → `AvatarProfile`)**
   - Derives a stable 64-bit integer seed via `hashlib.blake2b(name, seed)` (unaffected by
     `PYTHONHASHSEED`) to drive a local `random.Random` instance.
   - Selects gender-appropriate `hair_style` (5 per gender, 15 total) and `shirt_style`
     (4 per gender, 9 distinct cuts total), plus `hair_color`, `skin_color`, `shirt_color`,
     and a contrast-checked `shirt_accent` strictly from theme tokens in `Source/griductive/gui/theme.py`.
3. **Pure Geometric Rendering & Caching (`AvatarRenderer`, `render_avatar_surface`, `draw_avatar`)**
   - Renders minimalist, faceless default-style user icons (circular medallion + faceless
     circular head + clean geometric hair silhouette + smooth domed shoulders clipped to the
     medallion with a 1-shape neckline cue) strictly with Pygame primitives (`circle`,
     `ellipse`, `rect`, `polygon`, `arc`, `line`) — **zero external image files**.
   - Rasterizes at `2×` supersampling and downscales via `pygame.transform.smoothscale` for
     anti-aliased curves, then draws a crisp `1px` Graphic Realism frame at native pixel size.
   - Caches rendered `pygame.Surface` instances in a bounded LRU `OrderedDict` (`max_cache_size=256`,
     automatically cleared on `pygame.quit()`).

---

## 2. Quick Usage

### Predict Gender & Generate a Reproducible Profile

```python
from griductive.gui.avatar import (
    GenderPredictor,
    generate_avatar_profile,
    predict_gender,
)

# Default lookup (unknown / androgynous names -> "neutral")
predict_gender("Alice")              # -> "female"
predict_gender("Dr. Bob Smith")      # -> "male"
predict_gender("Xyzzy123")           # -> "neutral"

# Configurable fallback strategies: "neutral" | "male" | "female" | "seeded"
predict_gender("Xyzzy123", fallback="female")            # -> "female"
predict_gender("Xyzzy123", fallback="seeded", seed=42)   # -> deterministic choice

# Reusable predictor with strict "mostly_*" handling or regional bias
predictor = GenderPredictor(fallback="neutral", treat_mostly_as_binary=False, country="usa")
profile = generate_avatar_profile("Alice", seed=101, predictor=predictor)
```

### Render onto a Pygame Surface

```python
import pygame
from griductive.gui.avatar import AvatarRenderer, draw_avatar, render_avatar_surface
from griductive.gui.theme import COLOR_STATUS_INNOCENT

# Convenience helper (uses shared cached renderer)
portrait_surf = render_avatar_surface("Emma", size=64, seed=7)
profile = draw_avatar(screen, pygame.Rect(20, 20, 56, 56), "Alice", border_color=COLOR_STATUS_INNOCENT)

# Dedicated renderer instance (custom cache size or fallback predictor)
renderer = AvatarRenderer(predictor=GenderPredictor(fallback="seeded"), max_cache_size=128)
renderer.draw(screen, pygame.Rect(90, 20, 56, 56), "UnknownAgent", seed=99)
```

---

## 3. Error Handling & Edge Cases

| Case | Behavior |
| :--- | :--- |
| `None`, `""`, whitespace, or numeric-only names (`"12345"`) | `extract_first_name()` returns `""` → raw prediction `"unknown"` → resolves cleanly via configured `fallback` (default `"neutral"`). |
| Titles & honorifics (`"Dr. Alice Smith"`, `"Capt. Bob"`, `"Ms. Emma"`) | Leading honorifics are stripped automatically before first-name lookup. |
| Hyphenated & multi-word names (`"Bartholomew-Alexander"`) | Leading alphabetic given-name token is extracted (`"Bartholomew"` → `"male"`). |
| Alphanumeric identifiers (`"Char11"`) | Non-alphabetic characters are stripped (`"Char"`), falling back cleanly if unknown. |
| Androgynous (`"andy"`) or `"mostly_*"` names | `"andy"` uses `fallback`; `"mostly_male"` / `"mostly_female"` map to binary by default (`treat_mostly_as_binary=True`) or fall back when `treat_mostly_as_binary=False`. |
| Invalid `fallback` or explicit `gender` argument | Raises `ValueError` immediately with the allowed values listed. |
| Missing `gender-guesser` package or invalid `country` name | Caught gracefully inside `GenderPredictor` without crashing; falls back to `fallback`. |
| Tiny or degenerate render targets (`size < 16`, `Rect(0, 0, 0, 0)`) | `size` is clamped to `>= 16`; zero/negative rects return the `AvatarProfile` safely as a no-op. |
| `pygame.quit()` followed by `pygame.init()` | Registered quit hook clears cached surfaces automatically so stale SDL handles are never reused. |

---

## 4. Performance Notes

- **Dictionary startup:** `gender-guesser` is initialized once lazily on first lookup.
- **Lookup caching:** `GenderPredictor` caches up to `512` normalized `(name, fallback, seed)` lookups in O(1) LRU order.
- **Surface caching:** `AvatarRenderer` caches up to `256` rasterized `pygame.Surface` objects keyed by `(AvatarProfile, size, bordered, border_color, bg_color)`.
- **Measured throughput:** Cold generation + 2× supersampled rasterization of 100 unique `56×56` portraits and 500 warm cached blits completes in well under `1 s` total (verified in `tests/test_gui_avatar.py`), keeping 60 FPS board rendering virtually zero-cost after initial frame warm-up.
