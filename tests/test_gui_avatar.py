"""Unit, edge-case, performance, and Boundary 4 tests for procedural character avatars."""

from __future__ import annotations

import os
import sys
import time

import pytest

# Ensure headless driver for Pygame in CI / test environments
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from griductive.core.contracts import CellInfo, Clue, PublicState, RevealedCard  # noqa: E402
from griductive.gui import avatar, theme  # noqa: E402
from griductive.gui.avatar import (  # noqa: E402
    HAIR_STYLES_BY_GENDER,
    SHIRT_PALETTES_BY_GENDER,
    SHIRT_STYLES_BY_GENDER,
    AvatarProfile,
    AvatarRenderer,
    GenderPredictor,
    clear_avatar_cache,
    draw_avatar,
    extract_first_name,
    generate_avatar_profile,
    predict_gender,
    render_avatar_surface,
)
from griductive.gui.board import BoardRenderer  # noqa: E402
from griductive.gui.verdict_panel import VerdictPanel  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    """Initialises Pygame once for headless avatar rendering tests."""
    pygame.init()
    yield
    clear_avatar_cache()
    pygame.quit()


def test_extract_first_name_normalization_and_edge_cases():
    """Normalizes titles, multi-word names, hyphenated names, and degenerate inputs."""
    assert extract_first_name("Alice") == "Alice"
    assert extract_first_name("  Dr. Alice Smith ") == "Alice"
    assert extract_first_name("Capt. Bob") == "Bob"
    assert extract_first_name("Bartholomew-Alexander") == "Bartholomew"
    assert extract_first_name("Ms. Emma-Jane Watson") == "Emma"
    assert extract_first_name("Char11") == "Char"
    assert extract_first_name("") == ""
    assert extract_first_name("   ") == ""
    assert extract_first_name("12345") == ""
    assert extract_first_name(None) == ""


def test_gender_prediction_known_names_and_fallbacks():
    """Predicts male/female via gender-guesser and applies configurable fallbacks cleanly."""
    assert predict_gender("Alice") == "female"
    assert predict_gender("Emma") == "female"
    assert predict_gender("Hannah") == "female"
    assert predict_gender("Bob") == "male"
    assert predict_gender("David") == "male"
    assert predict_gender("Marcus") == "male"

    # Multi-word & titled names resolve via normalized first name
    assert predict_gender("Dr. Alice Smith") == "female"
    assert predict_gender("Bartholomew-Alexander") == "male"

    # Unknown / empty names default to neutral
    assert predict_gender("Xyzzy123") == "neutral"
    assert predict_gender("") == "neutral"
    assert predict_gender(None) == "neutral"

    # Configurable explicit fallbacks
    assert predict_gender("Xyzzy123", fallback="male") == "male"
    assert predict_gender("Xyzzy123", fallback="female") == "female"

    # Deterministic seeded fallback reproduces the exact same choice per (name, seed)
    seeded_a = predict_gender("Xyzzy123", fallback="seeded", seed=42)
    seeded_b = predict_gender("Xyzzy123", fallback="seeded", seed=42)
    assert seeded_a == seeded_b
    assert seeded_a in ("male", "female", "neutral")

    # Invalid fallback raises ValueError
    with pytest.raises(ValueError):
        GenderPredictor(fallback="invalid")  # type: ignore[arg-type]


def test_gender_predictor_androgynous_mostly_and_missing_detector(monkeypatch: pytest.MonkeyPatch):
    """Handles andy/mostly_* classifications and degrades gracefully if detector is absent."""

    class _StubDetector:
        def __init__(self, mapping: dict[str, str]) -> None:
            self.mapping = mapping

        def get_gender(self, name: str, country: str | None = None) -> str:
            return self.mapping.get(name.lower(), "unknown")

    stub = _StubDetector({"sam": "mostly_male", "alex": "andy", "pat": "mostly_female"})

    lenient = GenderPredictor(detector=stub, treat_mostly_as_binary=True, fallback="neutral")
    assert lenient.predict("Sam") == "male"
    assert lenient.predict("Pat") == "female"
    assert lenient.predict("Alex") == "neutral"
    assert lenient.predict("Alex", fallback="female") == "female"

    strict = GenderPredictor(detector=stub, treat_mostly_as_binary=False, fallback="neutral")
    assert strict.predict("Sam") == "neutral"
    assert strict.predict("Pat") == "neutral"

    # Simulate missing gender-guesser package cleanly without crashing
    monkeypatch.setattr(avatar, "_SHARED_DETECTOR", None)
    monkeypatch.setattr(avatar, "_DETECTOR_LOAD_ATTEMPTED", True)
    fallback_pred = GenderPredictor(fallback="neutral")
    assert fallback_pred.raw_prediction("Alice") == "unknown"
    assert fallback_pred.predict("Alice") == "neutral"
    assert fallback_pred.predict("Alice", fallback="male") == "male"

    # Reset singleton flag so subsequent tests use real gender-guesser again
    monkeypatch.setattr(avatar, "_DETECTOR_LOAD_ATTEMPTED", False)


def test_profile_generation_theme_tokens_and_deterministic_seeds():
    """Generates gender-appropriate traits strictly from theme palettes with deterministic seeds."""
    p1 = generate_avatar_profile("Alice", seed=101)
    p2 = generate_avatar_profile("Alice", seed=101)
    p3 = generate_avatar_profile("Alice", seed=202)
    assert p1 == p2
    assert p1.seed == p2.seed
    assert p1.seed != p3.seed
    assert p1.gender == "female"

    for name, expected_gender in (
        ("Alice", "female"),
        ("Bob", "male"),
        ("XyzzyUnknown", "neutral"),
    ):
        for seed in range(8):
            prof = generate_avatar_profile(name, seed=seed)
            assert prof.gender == expected_gender
            assert prof.hair_style in HAIR_STYLES_BY_GENDER[expected_gender]
            assert prof.shirt_style in SHIRT_STYLES_BY_GENDER[expected_gender]
            assert prof.hair_color in theme.AVATAR_HAIR_PALETTE
            assert prof.skin_color in theme.AVATAR_SKIN_PALETTE
            assert prof.shirt_color in SHIRT_PALETTES_BY_GENDER[expected_gender]
            assert prof.shirt_accent in theme.AVATAR_SHIRT_ACCENT_PALETTE

    # Explicit gender override & invalid gender validation
    forced = generate_avatar_profile("Alice", gender="neutral", seed=7)
    assert forced.gender == "neutral"
    assert forced.hair_style in HAIR_STYLES_BY_GENDER["neutral"]
    with pytest.raises(ValueError):
        generate_avatar_profile("Alice", gender="unknown")  # type: ignore[arg-type]


def test_all_geometric_hair_and_shirt_styles_render_cleanly():
    """Renders every hairstyle and shirt style across multiple sizes using Pygame primitives."""
    renderer = AvatarRenderer(max_cache_size=64)

    for gender_key in ("male", "female", "neutral"):
        hairs = HAIR_STYLES_BY_GENDER[gender_key]
        shirts = SHIRT_STYLES_BY_GENDER[gender_key]
        shirt_pal = SHIRT_PALETTES_BY_GENDER[gender_key]
        for idx, h_style in enumerate(hairs):
            s_style = shirts[idx % len(shirts)]
            prof = AvatarProfile(
                name=f"{gender_key}_{idx}",
                gender=gender_key,  # type: ignore[arg-type]
                hair_style=h_style,
                hair_color=theme.AVATAR_HAIR_PALETTE[idx % len(theme.AVATAR_HAIR_PALETTE)],
                skin_color=theme.AVATAR_SKIN_PALETTE[idx % len(theme.AVATAR_SKIN_PALETTE)],
                shirt_style=s_style,
                shirt_color=shirt_pal[idx % len(shirt_pal)],
                shirt_accent=theme.AVATAR_SHIRT_ACCENT_PALETTE[
                    idx % len(theme.AVATAR_SHIRT_ACCENT_PALETTE)
                ],
                seed=idx,
            )
            for sz in (30, 42, 64):
                surf = renderer.render_profile(prof, size=sz, bordered=True)
                assert surf.get_size() == (sz, sz)
                # Top border pixel reflects theme frame token
                assert surf.get_at((sz // 2, 0))[:3] == theme.COLOR_AVATAR_FRAME
                # Interior contains rendered character content (not flat backdrop)
                unique_colors = {
                    surf.get_at((x, y))[:3]
                    for x in range(4, sz - 4, 4)
                    for y in range(4, sz - 4, 4)
                }
                assert len(unique_colors) >= 4

    # Edge cases: tiny clamped size, borderless, empty rect draw no-op
    tiny_surf = render_avatar_surface("Alice", size=4, bordered=False)
    assert tiny_surf.get_size() == (16, 16)

    # Faceless minimalist silhouette check: center of circular head remains pure skin tone
    sample_prof = generate_avatar_profile("Bob", seed=1)
    face_check = renderer.render_profile(sample_prof, size=64, bordered=False)
    assert face_check.get_at((32, 28))[:3] == sample_prof.skin_color

    target = pygame.Surface((80, 80))
    returned = draw_avatar(target, pygame.Rect(0, 0, 0, 0), "Bob")
    assert returned.gender == "male"


def test_avatar_cache_hit_eviction_and_pygame_quit_survival():
    """Verifies LRU surface caching, bounded eviction, and safe cache reset across pygame.quit."""
    renderer = AvatarRenderer(max_cache_size=16)
    s1 = renderer.render_name("Alice", size=56)
    s2 = renderer.render_name("Alice", size=56)
    assert s1 is s2
    assert renderer.cache_size == 1

    # Fill beyond max_cache_size=16 -> bounded eviction keeps cache <= 16
    for i in range(25):
        renderer.render_name(f"Agent_{i}", size=48, seed=i)
    assert renderer.cache_size == 16

    # Default module cache survives pygame.quit() + pygame.init() cleanly
    before = render_avatar_surface("Emma", size=48)
    assert before.get_size() == (48, 48)
    pygame.quit()
    pygame.init()
    after = render_avatar_surface("Emma", size=48)
    assert after is not before
    assert after.get_size() == (48, 48)


def test_avatar_generation_performance_batch_and_cached_blits():
    """Generates 100 unique avatars quickly and blits 500 cached avatars at high frame budget."""
    renderer = AvatarRenderer(max_cache_size=256)
    names = [
        f"{base}{idx}"
        for idx in range(10)
        for base in (
            "Alice",
            "Bob",
            "Clara",
            "David",
            "Emma",
            "Frank",
            "Grace",
            "Henry",
            "Ivy",
            "Xyzzy",
        )
    ]
    assert len(names) == 100

    t0 = time.perf_counter()
    for idx, nm in enumerate(names):
        renderer.render_name(nm, size=56, seed=idx)
    cold_elapsed = time.perf_counter() - t0
    assert cold_elapsed < 3.0, f"Cold batch of 100 avatars too slow: {cold_elapsed:.3f}s"

    # Warm cached blit benchmark: 500 draws should easily run well under 60 FPS frame budgets
    canvas = pygame.Surface((128, 128))
    rect = pygame.Rect(10, 10, 56, 56)
    t1 = time.perf_counter()
    for idx in range(500):
        nm = names[idx % len(names)]
        renderer.draw(canvas, rect, nm, seed=idx % len(names))
    warm_elapsed = time.perf_counter() - t1
    assert warm_elapsed < 0.5, f"Warm 500 cached avatar blits too slow: {warm_elapsed:.3f}s"


def test_board_and_dossier_avatar_integration_respects_boundary_4():
    """Avatars render on BoardRenderer & VerdictPanel strictly from public names (Boundary 4)."""
    cells = (
        CellInfo("A1", "Alice", "Doctor"),
        CellInfo("B1", "Bob", "Judge"),
        CellInfo("C1", "Xyzzy", "Analyst"),
        CellInfo("A2", "David", "Blacksmith"),
        CellInfo("B2", "Emma", "Scholar"),
        CellInfo("C2", "Frank", "Guard"),
        CellInfo("A3", "Grace", "Farmer"),
        CellInfo("B3", "Henry", "Baker"),
        CellInfo("C3", "Ivy", "Innkeeper"),
    )
    state = PublicState(
        n=3,
        cells=cells,
        revealed=(RevealedCard("A1", "innocent", Clue("A1", "same", ("A1", "B2"))),),
        proved=(("A1", "innocent"),),
        unsolved=("B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
    )

    surf = pygame.Surface((1100, 760))
    board = BoardRenderer(pygame.Rect(40, 88, 740, 628), avatar_seed=77)
    board.render(surf, state, selected_cell="C1")

    panel = VerdictPanel(pygame.Rect(800, 212, 270, 496), avatar_seed=77)
    panel.set_selected_cell("C1")
    panel.render(surf, state, mouse_pos=(0, 0))

    # Boundary 4: avatar module must never import griductive.logic
    import griductive.gui.avatar  # noqa: F401

    loaded_modules = set(sys.modules.keys())
    assert "griductive.logic" not in loaded_modules
    assert "griductive.logic.dpll" not in loaded_modules
    assert "griductive.logic.encoder" not in loaded_modules
