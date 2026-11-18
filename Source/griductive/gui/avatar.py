"""Minimalist procedural gender-aware character avatar generator & renderer.

Predicts character gender from display names via ``gender-guesser`` (with configurable
fallback for unknown or androgynous names), deterministically generates theme-harmonized
traits (hair style/color, skin tone, minimalist outfit style/color), and renders clean,
faceless geometric user icons (circular medallion + circular head + domed shoulders)
using pure Pygame primitives — zero external images and strict Boundary 4 isolation.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Literal

import pygame

from griductive.gui.fx import lerp_color
from griductive.gui.theme import (
    AVATAR_HAIR_PALETTE,
    AVATAR_SHIRT_ACCENT_PALETTE,
    AVATAR_SHIRT_PALETTE_FEMALE,
    AVATAR_SHIRT_PALETTE_MALE,
    AVATAR_SHIRT_PALETTE_NEUTRAL,
    AVATAR_SKIN_PALETTE,
    CARD_CORNER_RADIUS,
    COLOR_AVATAR_BG,
    COLOR_AVATAR_FRAME,
    COLOR_AVATAR_HALO,
    COLOR_AVATAR_SPECULAR,
    COLOR_INK_DARK,
    COLOR_SURFACE_BORDER,
    ColorRGB,
)

Gender = Literal["male", "female", "neutral"]
FallbackStrategy = Literal["neutral", "male", "female", "seeded"]

_VALID_GENDERS: frozenset[str] = frozenset({"male", "female", "neutral"})
_VALID_FALLBACKS: frozenset[str] = frozenset({"neutral", "male", "female", "seeded"})

# Common English/tactical titles & honorifics stripped before first-name gender lookup
_HONORIFICS: frozenset[str] = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "miss",
        "mx",
        "dr",
        "prof",
        "professor",
        "sir",
        "lady",
        "lord",
        "capt",
        "captain",
        "sgt",
        "sergeant",
        "det",
        "detective",
        "insp",
        "inspector",
        "agent",
        "officer",
        "chief",
        "judge",
        "rev",
    }
)

# Minimalist gender-appropriate geometric hair silhouettes
HAIR_STYLES_BY_GENDER: dict[Gender, tuple[str, ...]] = {
    "male": ("short_crop", "side_part", "fade_quiff", "buzz", "spiky_tactical"),
    "female": ("long_straight", "bob_cut", "high_ponytail", "wavy_shoulder", "side_swept_bun"),
    "neutral": ("modern_bob", "textured_crop", "medium_layered", "beanie_cap", "slick_back"),
}

# Minimalist gender-appropriate geometric outfit cuts (clean dome + 1-shape neckline cue)
SHIRT_STYLES_BY_GENDER: dict[Gender, tuple[str, ...]] = {
    "male": ("collared_shirt", "tactical_jacket", "crew_tee", "v_neck_blazer"),
    "female": ("scoop_blouse", "turtleneck", "lapel_coat", "collar_sweater"),
    "neutral": ("turtleneck", "hoodie_collar", "tactical_jacket", "crew_tee"),
}

# Theme-tokenized outfit color pools per gender (defined in theme.py)
SHIRT_PALETTES_BY_GENDER: dict[Gender, tuple[ColorRGB, ...]] = {
    "male": AVATAR_SHIRT_PALETTE_MALE,
    "female": AVATAR_SHIRT_PALETTE_FEMALE,
    "neutral": AVATAR_SHIRT_PALETTE_NEUTRAL,
}

_SHARED_DETECTOR: Any | None = None
_DETECTOR_LOAD_ATTEMPTED: bool = False


def _pt(x: float, y: float) -> tuple[int, int]:
    """Rounds floating-point coordinates to an integer Pygame point."""
    return (int(round(x)), int(round(y)))


def _get_shared_detector() -> Any | None:
    """Lazily initializes a single shared ``gender_guesser.detector.Detector`` instance.

    Loading the 40k+ name dictionary once avoids repeated disk I/O when generating many
    avatars. If ``gender-guesser`` is unavailable at runtime, returns ``None`` so callers
    degrade cleanly to the configured fallback strategy.
    """
    global _SHARED_DETECTOR, _DETECTOR_LOAD_ATTEMPTED
    if not _DETECTOR_LOAD_ATTEMPTED:
        _DETECTOR_LOAD_ATTEMPTED = True
        try:
            from gender_guesser import detector as gg_detector

            _SHARED_DETECTOR = gg_detector.Detector(case_sensitive=False)
        except Exception:
            _SHARED_DETECTOR = None
    return _SHARED_DETECTOR


def extract_first_name(raw_name: str | None) -> str:
    """Normalizes a display name and extracts the primary first-name token for lookup.

    Strips surrounding whitespace, common titles/honorifics (e.g. ``Dr.``, ``Ms.``),
    punctuation, and trailing numeric suffixes. Splits hyphenated or multi-word names to
    isolate the leading alphabetic given name.

    Args:
        raw_name: Raw character display name (may be ``None`` or empty).

    Returns:
        Normalized first-name token, or ``""`` if no alphabetic name token is found.
    """
    if not raw_name or not isinstance(raw_name, str):
        return ""

    cleaned = raw_name.strip()
    if not cleaned:
        return ""

    raw_tokens = re.split(r"[\s/]+", cleaned)
    for token in raw_tokens:
        stripped = token.strip(".,;:!?\"'()[]{}_-")
        if not stripped or stripped.lower() in _HONORIFICS:
            continue

        for sub in stripped.split("-"):
            alpha_only = re.sub(r"[^A-Za-zÀ-ÖØ-öø-ÿ]", "", sub)
            if len(alpha_only) >= 2:
                return alpha_only

    return ""


def derive_seed(name: str | None, seed: int | str | None = None) -> int:
    """Derives a stable 64-bit deterministic integer seed from ``(name, seed)``.

    Uses ``hashlib.blake2b`` instead of Python's salted ``hash()`` so results remain
    identical across processes, platforms, and test runs.
    """
    norm_name = (name or "").strip().lower()
    payload = f"{norm_name}||{'' if seed is None else seed}".encode("utf-8")
    digest = hashlib.blake2b(payload, digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=False)


def _color_distance(c1: ColorRGB, c2: ColorRGB) -> float:
    """Returns perceptual Euclidean distance in RGB space for neckline/shirt contrast checks."""
    return math.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2)


def _clamp_color(color: ColorRGB) -> ColorRGB:
    """Clamps an RGB tuple safely to ``0..255`` integers."""
    return (
        max(0, min(255, int(color[0]))),
        max(0, min(255, int(color[1]))),
        max(0, min(255, int(color[2]))),
    )


@dataclass(frozen=True)
class AvatarProfile:
    """Immutable specification of a procedurally generated minimalist character avatar."""

    name: str
    gender: Gender
    hair_style: str
    hair_color: ColorRGB
    skin_color: ColorRGB
    shirt_style: str
    shirt_color: ColorRGB
    shirt_accent: ColorRGB
    seed: int


class GenderPredictor:
    """Predicts normalized character gender from names using ``gender-guesser``.

    Supports configurable fallback behavior for unknown or androgynous names, optional
    country bias, and internal caching for O(1) repeated lookups during 60 FPS rendering.
    """

    def __init__(
        self,
        *,
        fallback: FallbackStrategy = "neutral",
        treat_mostly_as_binary: bool = True,
        country: str | None = None,
        detector: Any | None = None,
        max_cache_size: int = 512,
    ) -> None:
        if fallback not in _VALID_FALLBACKS:
            raise ValueError(
                f"Invalid fallback strategy {fallback!r}; "
                f"expected one of {sorted(_VALID_FALLBACKS)}."
            )
        self.fallback: FallbackStrategy = fallback
        self.treat_mostly_as_binary = bool(treat_mostly_as_binary)
        self.country = country
        self._custom_detector = detector
        self._max_cache_size = max(1, int(max_cache_size))
        self._cache: OrderedDict[tuple[str, str | None, str | int | None], Gender] = OrderedDict()

    @property
    def detector(self) -> Any | None:
        """Returns the active ``gender-guesser`` detector instance (or ``None`` if unavailable)."""
        if self._custom_detector is not None:
            return self._custom_detector
        return _get_shared_detector()

    def clear_cache(self) -> None:
        """Clears cached gender predictions."""
        self._cache.clear()

    def raw_prediction(self, name: str | None) -> str:
        """Returns the raw ``gender-guesser`` classification string for ``name``.

        Possible values are ``"male"``, ``"mostly_male"``, ``"female"``,
        ``"mostly_female"``, ``"andy"``, or ``"unknown"``.
        """
        first_name = extract_first_name(name)
        if not first_name:
            return "unknown"

        det = self.detector
        if det is None:
            return "unknown"

        try:
            if self.country:
                return str(det.get_gender(first_name, country=self.country))
            return str(det.get_gender(first_name))
        except Exception:
            try:
                return str(det.get_gender(first_name))
            except Exception:
                return "unknown"

    def _resolve_fallback(
        self,
        name: str | None,
        fallback: FallbackStrategy,
        seed: int | str | None,
    ) -> Gender:
        """Resolves unknown/ambiguous predictions according to ``fallback``."""
        if fallback in ("neutral", "male", "female"):
            return fallback
        rng = random.Random(derive_seed(name, seed))
        return rng.choice(("male", "female", "neutral"))

    def predict(
        self,
        name: str | None,
        *,
        fallback: FallbackStrategy | None = None,
        seed: int | str | None = None,
    ) -> Gender:
        """Predicts ``"male"``, ``"female"``, or ``"neutral"`` for ``name``.

        Args:
            name: Character display name (e.g. ``"Alice"``, ``"Dr. Bob Smith"``, ``"Char11"``).
            fallback: Optional per-call override of this predictor's fallback strategy.
            seed: Optional seed used only when ``fallback == "seeded"``.

        Returns:
            Normalized gender category: ``"male"``, ``"female"``, or ``"neutral"``.
        """
        active_fallback = self.fallback if fallback is None else fallback
        if active_fallback not in _VALID_FALLBACKS:
            raise ValueError(
                f"Invalid fallback strategy {active_fallback!r}; "
                f"expected one of {sorted(_VALID_FALLBACKS)}."
            )

        norm_key = (name or "").strip().lower()
        cache_seed = seed if active_fallback == "seeded" else None
        cache_key = (norm_key, active_fallback, cache_seed)
        cached = self._cache.get(cache_key)
        if cached is not None:
            self._cache.move_to_end(cache_key)
            return cached

        raw = self.raw_prediction(name)
        if raw == "male":
            result: Gender = "male"
        elif raw == "female":
            result = "female"
        elif raw == "mostly_male":
            result = (
                "male"
                if self.treat_mostly_as_binary
                else self._resolve_fallback(name, active_fallback, seed)
            )
        elif raw == "mostly_female":
            result = (
                "female"
                if self.treat_mostly_as_binary
                else self._resolve_fallback(name, active_fallback, seed)
            )
        else:
            result = self._resolve_fallback(name, active_fallback, seed)

        self._cache[cache_key] = result
        if len(self._cache) > self._max_cache_size:
            self._cache.popitem(last=False)
        return result


class AvatarRenderer:
    """Renders minimalist faceless ``AvatarProfile`` icons via Pygame primitives with LRU caching.

    Uses a clean default-avatar silhouette: a circular medallion containing a faceless
    circular head, minimal geometric hair cap/back silhouette, and a smooth domed torso
    clipped cleanly to the medallion perimeter with a minimal 1-shape neckline cue.
    """

    def __init__(
        self,
        *,
        predictor: GenderPredictor | None = None,
        max_cache_size: int = 256,
        supersample: int = 2,
    ) -> None:
        self.predictor = predictor or GenderPredictor()
        self._max_cache_size = max(16, int(max_cache_size))
        self._supersample = max(1, min(3, int(supersample)))
        self._surface_cache: OrderedDict[
            tuple[AvatarProfile, int, bool, ColorRGB, ColorRGB],
            pygame.Surface,
        ] = OrderedDict()

    @property
    def cache_size(self) -> int:
        """Number of rasterized avatar surfaces currently cached."""
        return len(self._surface_cache)

    def clear_cache(self) -> None:
        """Evicts all cached avatar surfaces."""
        self._surface_cache.clear()

    def build_profile(
        self,
        name: str | None,
        *,
        seed: int | str | None = None,
        gender: Gender | None = None,
        fallback: FallbackStrategy | None = None,
    ) -> AvatarProfile:
        """Creates a deterministic ``AvatarProfile`` using this renderer's predictor."""
        return generate_avatar_profile(
            name,
            seed=seed,
            gender=gender,
            fallback=fallback if fallback is not None else self.predictor.fallback,
            predictor=self.predictor,
        )

    def render_profile(
        self,
        profile: AvatarProfile,
        size: int = 64,
        *,
        bordered: bool = True,
        border_color: ColorRGB | None = None,
        bg_color: ColorRGB | None = None,
    ) -> pygame.Surface:
        """Renders (or retrieves from cache) a square ``size x size`` procedural avatar surface."""
        target_size = max(16, int(size))
        frame_col = COLOR_AVATAR_FRAME if border_color is None else _clamp_color(border_color)
        backdrop_col = COLOR_AVATAR_BG if bg_color is None else _clamp_color(bg_color)
        cache_key = (profile, target_size, bool(bordered), frame_col, backdrop_col)

        cached = self._surface_cache.get(cache_key)
        if cached is not None:
            self._surface_cache.move_to_end(cache_key)
            return cached

        surf = self._rasterize_profile(
            profile,
            target_size=target_size,
            bordered=bool(bordered),
            border_color=frame_col,
            bg_color=backdrop_col,
        )
        self._surface_cache[cache_key] = surf
        if len(self._surface_cache) > self._max_cache_size:
            self._surface_cache.popitem(last=False)
        return surf

    def render_name(
        self,
        name: str | None,
        size: int = 64,
        *,
        seed: int | str | None = None,
        gender: Gender | None = None,
        fallback: FallbackStrategy | None = None,
        bordered: bool = True,
        border_color: ColorRGB | None = None,
        bg_color: ColorRGB | None = None,
    ) -> pygame.Surface:
        """Generates a profile for ``name`` and renders its cached ``pygame.Surface``."""
        profile = self.build_profile(name, seed=seed, gender=gender, fallback=fallback)
        return self.render_profile(
            profile,
            size=size,
            bordered=bordered,
            border_color=border_color,
            bg_color=bg_color,
        )

    def draw(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        name_or_profile: str | AvatarProfile | None,
        *,
        seed: int | str | None = None,
        gender: Gender | None = None,
        fallback: FallbackStrategy | None = None,
        bordered: bool = True,
        border_color: ColorRGB | None = None,
        bg_color: ColorRGB | None = None,
    ) -> AvatarProfile:
        """Blits a procedural avatar centered inside ``rect`` and returns its ``AvatarProfile``."""
        if isinstance(name_or_profile, AvatarProfile):
            profile = name_or_profile
        else:
            profile = self.build_profile(
                name_or_profile,
                seed=seed,
                gender=gender,
                fallback=fallback,
            )

        if rect.width <= 0 or rect.height <= 0:
            return profile

        side = max(16, min(rect.width, rect.height))
        avatar_surf = self.render_profile(
            profile,
            size=side,
            bordered=bordered,
            border_color=border_color,
            bg_color=bg_color,
        )
        dest = avatar_surf.get_rect(center=rect.center)
        surface.blit(avatar_surf, dest)
        return profile

    def _rasterize_profile(
        self,
        profile: AvatarProfile,
        *,
        target_size: int,
        bordered: bool,
        border_color: ColorRGB,
        bg_color: ColorRGB,
    ) -> pygame.Surface:
        """Draws a minimalist faceless circular user icon on a supersampled canvas."""
        scale = self._supersample
        s = max(48, target_size * scale)
        canvas = pygame.Surface((s, s), pygame.SRCALPHA)
        canvas.fill((*bg_color, 255))

        cx = s * 0.5
        cy = s * 0.5
        badge_r = int(round(s * 0.43))

        # Render icon silhouette onto an alpha layer, then mask crisply to the circular medallion
        medallion = pygame.Surface((s, s), pygame.SRCALPHA)
        pygame.draw.circle(medallion, (*COLOR_AVATAR_HALO, 255), _pt(cx, cy), badge_r)

        # Clean default-avatar geometry: faceless circle head + separated smooth domed shoulders
        head_r = s * 0.175
        head_cy = s * 0.39
        if profile.gender == "male":
            dome_w = s * 0.68
            dome_top = s * 0.635
        elif profile.gender == "female":
            dome_w = s * 0.60
            dome_top = s * 0.65
        else:
            dome_w = s * 0.64
            dome_top = s * 0.642

        hair_dark = lerp_color(profile.hair_color, COLOR_INK_DARK, 0.22)
        shirt_dark = lerp_color(profile.shirt_color, COLOR_INK_DARK, 0.24)

        # 1. Back hair silhouette (clean flat shape behind head & shoulders for longer cuts)
        self._draw_back_hair(
            medallion,
            style=profile.hair_style,
            cx=cx,
            head_cy=head_cy,
            head_r=head_r,
            s=s,
            hair_color=profile.hair_color,
            hair_dark=hair_dark,
            accent_color=profile.shirt_accent,
        )

        # 2. Minimalist domed shoulders & single-cue neckline (no complex collars/buttons)
        self._draw_minimal_outfit(
            medallion,
            style=profile.shirt_style,
            cx=cx,
            dome_top=dome_top,
            dome_w=dome_w,
            s=s,
            shirt_color=profile.shirt_color,
            shirt_dark=shirt_dark,
            accent_color=profile.shirt_accent,
            halo_color=COLOR_AVATAR_HALO,
        )

        # 3. Pure faceless geometric circle head (zero eyes, brows, nose, mouth, or ears)
        pygame.draw.circle(medallion, profile.skin_color, _pt(cx, head_cy), int(round(head_r)))

        # 4. Minimalist front hair cap / beanie
        self._draw_front_hair(
            medallion,
            style=profile.hair_style,
            cx=cx,
            head_cy=head_cy,
            head_r=head_r,
            s=s,
            hair_color=profile.hair_color,
            hair_dark=hair_dark,
            accent_color=profile.shirt_accent,
        )

        # Apply circular medallion mask so domed shoulders terminate crisply along the circle edge
        circle_mask = pygame.Surface((s, s), pygame.SRCALPHA)
        pygame.draw.circle(circle_mask, (255, 255, 255, 255), _pt(cx, cy), badge_r)
        medallion.blit(circle_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        canvas.blit(medallion, (0, 0))

        # Subtle circular medallion rim
        ring_color = lerp_color(COLOR_AVATAR_HALO, COLOR_SURFACE_BORDER, 0.65)
        pygame.draw.circle(canvas, ring_color, _pt(cx, cy), badge_r, width=max(1, scale))

        if s != target_size:
            final_surf = pygame.transform.smoothscale(canvas, (target_size, target_size))
        else:
            final_surf = canvas

        # Crisp 1px Graphic Realism outer frame at native resolution
        if bordered:
            frame_rect = pygame.Rect(0, 0, target_size, target_size)
            pygame.draw.rect(
                final_surf,
                border_color,
                frame_rect,
                width=1,
                border_radius=CARD_CORNER_RADIUS,
            )
            if target_size >= 36:
                tick = 3
                tick_col = lerp_color(border_color, COLOR_AVATAR_SPECULAR, 0.25)
                pygame.draw.line(final_surf, tick_col, (1, 1), (1 + tick, 1), 1)
                pygame.draw.line(final_surf, tick_col, (1, 1), (1, 1 + tick), 1)
                br = target_size - 2
                pygame.draw.line(final_surf, tick_col, (br, br), (br - tick, br), 1)
                pygame.draw.line(final_surf, tick_col, (br, br), (br, br - tick), 1)

        return final_surf

    @staticmethod
    def _draw_back_hair(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        head_cy: float,
        head_r: float,
        s: int,
        hair_color: ColorRGB,
        hair_dark: ColorRGB,
        accent_color: ColorRGB,
    ) -> None:
        """Draws clean flat geometric back-hair silhouettes behind the circular head."""
        if style == "long_straight":
            w = head_r * 2.55
            h = head_r * 2.95
            rect = pygame.Rect(
                int(round(cx - w * 0.5)),
                int(round(head_cy - head_r * 1.10)),
                int(round(w)),
                int(round(h)),
            )
            r_top = int(round(head_r * 1.25))
            r_bot = int(round(head_r * 0.45))
            pygame.draw.rect(
                canvas,
                hair_dark,
                rect,
                border_top_left_radius=r_top,
                border_top_right_radius=r_top,
                border_bottom_left_radius=r_bot,
                border_bottom_right_radius=r_bot,
            )
        elif style in ("bob_cut", "modern_bob"):
            w = head_r * 2.50
            h = head_r * 2.25
            rect = pygame.Rect(
                int(round(cx - w * 0.5)),
                int(round(head_cy - head_r * 1.12)),
                int(round(w)),
                int(round(h)),
            )
            r_top = int(round(head_r * 1.20))
            r_bot = int(round(head_r * 0.72))
            pygame.draw.rect(
                canvas,
                hair_dark,
                rect,
                border_top_left_radius=r_top,
                border_top_right_radius=r_top,
                border_bottom_left_radius=r_bot,
                border_bottom_right_radius=r_bot,
            )
        elif style == "wavy_shoulder":
            # Smooth rounded hourglass silhouette built from 3 clean overlapping circles
            top_r = int(round(head_r * 1.22))
            pygame.draw.circle(canvas, hair_dark, _pt(cx, head_cy - head_r * 0.04), top_r)
            low_r = int(round(head_r * 0.78))
            for side_sign in (-1, 1):
                pygame.draw.circle(
                    canvas,
                    hair_dark,
                    _pt(cx + side_sign * head_r * 0.78, head_cy + head_r * 0.78),
                    low_r,
                )
        elif style == "high_ponytail":
            # Clean circular bun perched smoothly at crown + minimal band
            bun_r = int(round(head_r * 0.56))
            pygame.draw.circle(canvas, hair_color, _pt(cx, head_cy - head_r * 1.32), bun_r)
            band = pygame.Rect(
                int(round(cx - head_r * 0.36)),
                int(round(head_cy - head_r * 1.08)),
                int(round(head_r * 0.72)),
                max(2, int(round(s * 0.036))),
            )
            pygame.draw.rect(canvas, accent_color, band, border_radius=max(1, int(round(s * 0.02))))
        elif style == "side_swept_bun":
            bun_r = int(round(head_r * 0.52))
            pygame.draw.circle(
                canvas,
                hair_color,
                _pt(cx + head_r * 0.92, head_cy - head_r * 0.72),
                bun_r,
            )
        elif style == "medium_layered":
            w = head_r * 2.42
            h = head_r * 2.38
            rect = pygame.Rect(
                int(round(cx - w * 0.5)),
                int(round(head_cy - head_r * 1.08)),
                int(round(w)),
                int(round(h)),
            )
            pygame.draw.ellipse(canvas, hair_dark, rect)

    @staticmethod
    def _draw_minimal_outfit(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        dome_top: float,
        dome_w: float,
        s: int,
        shirt_color: ColorRGB,
        shirt_dark: ColorRGB,
        accent_color: ColorRGB,
        halo_color: ColorRGB,
    ) -> None:
        """Draws a clean default-avatar shoulder dome with one minimalist neckline cue."""
        # Primary smooth shoulder dome (mirrors classic default user icon curve)
        dome_h = s * 0.62
        dome_rect = pygame.Rect(
            int(round(cx - dome_w * 0.5)),
            int(round(dome_top)),
            int(round(dome_w)),
            int(round(dome_h)),
        )
        pygame.draw.ellipse(canvas, shirt_color, dome_rect)

        neck_w = dome_w * 0.26
        line_w = max(2, int(round(s * 0.024)))

        if style == "crew_tee":
            # Pure dome + minimal curved collar band
            collar = pygame.Rect(
                int(round(cx - neck_w * 0.72)),
                int(round(dome_top - s * 0.045)),
                int(round(neck_w * 1.44)),
                int(round(s * 0.11)),
            )
            pygame.draw.arc(canvas, accent_color, collar, math.pi + 0.15, math.tau - 0.15, line_w)

        elif style == "collared_shirt":
            # Minimal flat V-collar triangle at top center
            v_pts = [
                _pt(cx - neck_w * 0.62, dome_top + s * 0.01),
                _pt(cx + neck_w * 0.62, dome_top + s * 0.01),
                _pt(cx, dome_top + s * 0.12),
            ]
            pygame.draw.polygon(canvas, accent_color, v_pts)

        elif style == "tactical_jacket":
            # Clean center zip line + small inner V
            v_pts = [
                _pt(cx - neck_w * 0.48, dome_top),
                _pt(cx + neck_w * 0.48, dome_top),
                _pt(cx, dome_top + s * 0.10),
            ]
            pygame.draw.polygon(canvas, accent_color, v_pts)
            pygame.draw.line(
                canvas,
                shirt_dark,
                _pt(cx, dome_top + s * 0.10),
                _pt(cx, s),
                max(2, int(round(s * 0.022))),
            )

        elif style == "v_neck_blazer":
            # Clean minimal wide V-neckline cutout
            v_pts = [
                _pt(cx - neck_w * 0.78, dome_top + s * 0.01),
                _pt(cx + neck_w * 0.78, dome_top + s * 0.01),
                _pt(cx, dome_top + s * 0.17),
            ]
            pygame.draw.polygon(canvas, accent_color, v_pts)

        elif style == "scoop_blouse":
            # Clean shallow U-scoop exposing medallion backdrop at top of dome
            scoop = pygame.Rect(
                int(round(cx - neck_w * 0.85)),
                int(round(dome_top - s * 0.055)),
                int(round(neck_w * 1.70)),
                int(round(s * 0.12)),
            )
            pygame.draw.ellipse(canvas, halo_color, scoop)
            pygame.draw.arc(canvas, accent_color, scoop, math.pi + 0.2, math.tau - 0.2, line_w)

        elif style == "turtleneck":
            # Minimal flat raised neckband pill sitting flush atop the dome
            pill_w = neck_w * 1.15
            pill_h = s * 0.075
            pill = pygame.Rect(
                int(round(cx - pill_w * 0.5)),
                int(round(dome_top - pill_h * 0.45)),
                int(round(pill_w)),
                int(round(pill_h)),
            )
            pygame.draw.rect(
                canvas,
                shirt_dark,
                pill,
                border_radius=max(2, int(round(pill_h * 0.45))),
            )

        elif style == "lapel_coat":
            # Minimal twin angled collar strokes flanking a narrow inner accent strip
            strip = pygame.Rect(
                int(round(cx - neck_w * 0.36)),
                int(round(dome_top)),
                int(round(neck_w * 0.72)),
                int(round(s * 0.30)),
            )
            pygame.draw.rect(canvas, accent_color, strip)
            for side_sign in (-1, 1):
                lapel = [
                    _pt(cx + side_sign * neck_w * 0.34, dome_top),
                    _pt(cx + side_sign * neck_w * 0.95, dome_top + s * 0.06),
                    _pt(cx + side_sign * neck_w * 0.34, dome_top + s * 0.20),
                ]
                pygame.draw.polygon(canvas, shirt_dark, lapel)

        elif style == "collar_sweater":
            # Clean rounded collar band in accent tone
            collar = pygame.Rect(
                int(round(cx - neck_w * 0.80)),
                int(round(dome_top - s * 0.04)),
                int(round(neck_w * 1.60)),
                int(round(s * 0.11)),
            )
            pygame.draw.arc(
                canvas,
                accent_color,
                collar,
                math.pi + 0.1,
                math.tau - 0.1,
                max(3, int(round(s * 0.036))),
            )

        elif style == "hoodie_collar":
            # Clean thick curved hood rim hugging the top of the dome
            hood = pygame.Rect(
                int(round(cx - neck_w * 0.92)),
                int(round(dome_top - s * 0.04)),
                int(round(neck_w * 1.84)),
                int(round(s * 0.12)),
            )
            pygame.draw.arc(
                canvas,
                shirt_dark,
                hood,
                math.pi + 0.05,
                math.tau - 0.05,
                max(3, int(round(s * 0.042))),
            )

    @staticmethod
    def _draw_front_hair(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        head_cy: float,
        head_r: float,
        s: int,
        hair_color: ColorRGB,
        hair_dark: ColorRGB,
        accent_color: ColorRGB,
    ) -> None:
        """Draws clean, minimalist geometric hair cap or beanie over the circular head."""
        top_y = head_cy - head_r

        if style == "beanie_cap":
            cap_base = lerp_color(hair_dark, accent_color, 0.45)
            cap_cuff = lerp_color(cap_base, COLOR_AVATAR_SPECULAR, 0.20)
            dome = pygame.Rect(
                int(round(cx - head_r * 1.06)),
                int(round(top_y - head_r * 0.22)),
                int(round(head_r * 2.12)),
                int(round(head_r * 1.10)),
            )
            pygame.draw.ellipse(canvas, cap_base, dome)
            cuff = pygame.Rect(
                int(round(cx - head_r * 1.12)),
                int(round(top_y + head_r * 0.26)),
                int(round(head_r * 2.24)),
                int(round(head_r * 0.34)),
            )
            pygame.draw.rect(canvas, cap_cuff, cuff, border_radius=max(2, int(round(s * 0.025))))
            return

        if style == "buzz":
            # Minimal tight cap along top third of head circle
            buzz_rect = pygame.Rect(
                int(round(cx - head_r * 1.02)),
                int(round(top_y - head_r * 0.04)),
                int(round(head_r * 2.04)),
                int(round(head_r * 0.78)),
            )
            pygame.draw.ellipse(canvas, hair_color, buzz_rect)
            return

        # Standard clean crown silhouette hugging the upper head circle
        crown = pygame.Rect(
            int(round(cx - head_r * 1.08)),
            int(round(top_y - head_r * 0.14)),
            int(round(head_r * 2.16)),
            int(round(head_r * 0.94)),
        )

        if style == "short_crop":
            pygame.draw.ellipse(canvas, hair_color, crown)
        elif style == "side_part":
            pygame.draw.ellipse(canvas, hair_color, crown)
            swept = [
                _pt(cx - head_r * 0.95, head_cy - head_r * 0.32),
                _pt(cx - head_r * 0.35, top_y - head_r * 0.18),
                _pt(cx + head_r * 0.95, top_y + head_r * 0.05),
                _pt(cx + head_r * 1.02, head_cy - head_r * 0.25),
                _pt(cx - head_r * 0.20, head_cy - head_r * 0.40),
            ]
            pygame.draw.polygon(canvas, hair_color, swept)
        elif style == "fade_quiff":
            quiff = pygame.Rect(
                int(round(cx - head_r * 0.96)),
                int(round(top_y - head_r * 0.30)),
                int(round(head_r * 1.98)),
                int(round(head_r * 0.92)),
            )
            pygame.draw.ellipse(canvas, hair_color, quiff)
        elif style == "spiky_tactical":
            # Clean geometric angled flat crest (minimalist, non-cartoon)
            crest = [
                _pt(cx - head_r * 1.04, head_cy - head_r * 0.25),
                _pt(cx - head_r * 0.85, top_y - head_r * 0.16),
                _pt(cx, top_y - head_r * 0.28),
                _pt(cx + head_r * 0.85, top_y - head_r * 0.16),
                _pt(cx + head_r * 1.04, head_cy - head_r * 0.25),
                _pt(cx, head_cy - head_r * 0.36),
            ]
            pygame.draw.polygon(canvas, hair_color, crest)
        elif style in ("long_straight", "medium_layered"):
            pygame.draw.ellipse(canvas, hair_color, crown)
            # Clean symmetric center-parted bangs
            for side_sign in (-1, 1):
                part = [
                    _pt(cx, top_y - head_r * 0.08),
                    _pt(cx + side_sign * head_r * 1.08, head_cy - head_r * 0.28),
                    _pt(cx + side_sign * head_r * 1.02, head_cy + head_r * 0.12),
                    _pt(cx + side_sign * head_r * 0.22, head_cy - head_r * 0.42),
                ]
                pygame.draw.polygon(canvas, hair_color, part)
        elif style in ("bob_cut", "modern_bob"):
            pygame.draw.ellipse(canvas, hair_color, crown)
            fringe = pygame.Rect(
                int(round(cx - head_r * 1.00)),
                int(round(top_y + head_r * 0.18)),
                int(round(head_r * 2.00)),
                int(round(head_r * 0.36)),
            )
            pygame.draw.rect(
                canvas,
                hair_color,
                fringe,
                border_bottom_left_radius=max(2, int(round(s * 0.025))),
                border_bottom_right_radius=max(2, int(round(s * 0.025))),
            )
        elif style in ("wavy_shoulder", "side_swept_bun"):
            pygame.draw.ellipse(canvas, hair_color, crown)
            swoop = [
                _pt(cx - head_r * 1.05, head_cy - head_r * 0.22),
                _pt(cx - head_r * 0.42, top_y - head_r * 0.10),
                _pt(cx + head_r * 1.05, head_cy - head_r * 0.26),
                _pt(cx - head_r * 0.20, head_cy - head_r * 0.42),
            ]
            pygame.draw.polygon(canvas, hair_color, swoop)
        elif style in ("high_ponytail", "slick_back", "textured_crop"):
            pygame.draw.ellipse(canvas, hair_color, crown)


def generate_avatar_profile(
    name: str | None,
    *,
    seed: int | str | None = None,
    gender: Gender | None = None,
    fallback: FallbackStrategy = "neutral",
    predictor: GenderPredictor | None = None,
) -> AvatarProfile:
    """Deterministically generates a theme-harmonized ``AvatarProfile`` from a character name.

    Args:
        name: Character display name (used for gender inference and deterministic seeding).
        seed: Optional seed value to reproduce or vary generated traits deterministically.
        gender: Optional explicit gender override (``"male"``, ``"female"``, ``"neutral"``).
        fallback: Fallback strategy when name is unknown/ambiguous (``"neutral"``, ``"male"``,
            ``"female"``, or ``"seeded"``).
        predictor: Optional custom ``GenderPredictor`` instance.

    Returns:
        Frozen ``AvatarProfile`` containing gender and all visual traits sourced from theme tokens.
    """
    display_name = (name or "").strip()

    if gender is not None:
        if gender not in _VALID_GENDERS:
            raise ValueError(
                f"Invalid gender {gender!r}; expected one of {sorted(_VALID_GENDERS)}."
            )
        resolved_gender: Gender = gender
    else:
        active_predictor = predictor or _DEFAULT_PREDICTOR
        resolved_gender = active_predictor.predict(display_name, fallback=fallback, seed=seed)

    derived_seed = derive_seed(display_name, seed)
    rng = random.Random(derived_seed)

    hair_style = rng.choice(HAIR_STYLES_BY_GENDER[resolved_gender])
    hair_color = rng.choice(AVATAR_HAIR_PALETTE)
    skin_color = rng.choice(AVATAR_SKIN_PALETTE)
    shirt_style = rng.choice(SHIRT_STYLES_BY_GENDER[resolved_gender])
    shirt_color = rng.choice(SHIRT_PALETTES_BY_GENDER[resolved_gender])

    accent_candidates = list(AVATAR_SHIRT_ACCENT_PALETTE)
    rng.shuffle(accent_candidates)
    shirt_accent = accent_candidates[0]
    for candidate in accent_candidates:
        if _color_distance(candidate, shirt_color) >= 70.0:
            shirt_accent = candidate
            break

    return AvatarProfile(
        name=display_name,
        gender=resolved_gender,
        hair_style=hair_style,
        hair_color=hair_color,
        skin_color=skin_color,
        shirt_style=shirt_style,
        shirt_color=shirt_color,
        shirt_accent=shirt_accent,
        seed=derived_seed,
    )


# Module-level default instances with automatic Pygame quit cleanup
_DEFAULT_PREDICTOR = GenderPredictor()
_DEFAULT_RENDERER = AvatarRenderer(predictor=_DEFAULT_PREDICTOR)
_QUIT_HOOK_REGISTERED = False


def _on_pygame_quit() -> None:
    """Clears cached Pygame avatar surfaces when SDL shuts down."""
    global _QUIT_HOOK_REGISTERED
    _DEFAULT_RENDERER.clear_cache()
    _QUIT_HOOK_REGISTERED = False


def _ensure_quit_hook() -> None:
    """Registers avatar surface cache cleanup on ``pygame.quit()``."""
    global _QUIT_HOOK_REGISTERED
    if not _QUIT_HOOK_REGISTERED:
        pygame.register_quit(_on_pygame_quit)
        _QUIT_HOOK_REGISTERED = True


def predict_gender(
    name: str | None,
    *,
    fallback: FallbackStrategy = "neutral",
    treat_mostly_as_binary: bool = True,
    country: str | None = None,
    seed: int | str | None = None,
) -> Gender:
    """Convenience function predicting ``"male"``, ``"female"``, or ``"neutral"`` from ``name``."""
    if treat_mostly_as_binary and country is None:
        return _DEFAULT_PREDICTOR.predict(name, fallback=fallback, seed=seed)
    custom = GenderPredictor(
        fallback=fallback,
        treat_mostly_as_binary=treat_mostly_as_binary,
        country=country,
    )
    return custom.predict(name, seed=seed)


def render_avatar_surface(
    name_or_profile: str | AvatarProfile | None,
    size: int = 64,
    *,
    seed: int | str | None = None,
    gender: Gender | None = None,
    fallback: FallbackStrategy = "neutral",
    bordered: bool = True,
    border_color: ColorRGB | None = None,
    bg_color: ColorRGB | None = None,
) -> pygame.Surface:
    """Convenience helper returning a cached ``size x size`` procedural avatar surface."""
    _ensure_quit_hook()
    if isinstance(name_or_profile, AvatarProfile):
        return _DEFAULT_RENDERER.render_profile(
            name_or_profile,
            size=size,
            bordered=bordered,
            border_color=border_color,
            bg_color=bg_color,
        )
    return _DEFAULT_RENDERER.render_name(
        name_or_profile,
        size=size,
        seed=seed,
        gender=gender,
        fallback=fallback,
        bordered=bordered,
        border_color=border_color,
        bg_color=bg_color,
    )


def draw_avatar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    name_or_profile: str | AvatarProfile | None,
    *,
    seed: int | str | None = None,
    gender: Gender | None = None,
    fallback: FallbackStrategy = "neutral",
    bordered: bool = True,
    border_color: ColorRGB | None = None,
    bg_color: ColorRGB | None = None,
) -> AvatarProfile:
    """Convenience helper blitting a procedural avatar inside ``rect`` on ``surface``."""
    _ensure_quit_hook()
    return _DEFAULT_RENDERER.draw(
        surface,
        rect,
        name_or_profile,
        seed=seed,
        gender=gender,
        fallback=fallback,
        bordered=bordered,
        border_color=border_color,
        bg_color=bg_color,
    )


def clear_avatar_cache() -> None:
    """Clears both the default gender prediction cache and rasterized avatar surface cache."""
    _DEFAULT_PREDICTOR.clear_cache()
    _DEFAULT_RENDERER.clear_cache()
