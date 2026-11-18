"""Procedural gender-aware character avatar generator & renderer for Griductive GUI.

Predicts character gender from display names via ``gender-guesser`` (with configurable
fallback for unknown or androgynous names), deterministically generates theme-harmonized
character traits (hair style/color, skin tone, outfit style/color), and renders crisp
geometric bust icons using pure Pygame primitives — zero external image assets and strict
Boundary 4 isolation (avatars depend solely on public character names, never hidden state).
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
    COLOR_AVATAR_FEATURE_DARK,
    COLOR_AVATAR_FRAME,
    COLOR_AVATAR_HALO,
    COLOR_AVATAR_MOUTH,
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

# Gender-appropriate geometric hair styles
HAIR_STYLES_BY_GENDER: dict[Gender, tuple[str, ...]] = {
    "male": ("short_crop", "side_part", "fade_quiff", "buzz", "spiky_tactical"),
    "female": ("long_straight", "bob_cut", "high_ponytail", "wavy_shoulder", "side_swept_bun"),
    "neutral": ("modern_bob", "textured_crop", "medium_layered", "beanie_cap", "slick_back"),
}

# Gender-appropriate geometric outfit / shirt styles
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

        # For hyphenated names (e.g. "Bartholomew-Alexander"), prefer the leading part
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
    """Returns perceptual Euclidean distance in RGB space for collar/shirt contrast checks."""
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
    """Immutable specification of a procedurally generated character avatar."""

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
    """Renders ``AvatarProfile`` portraits via pure Pygame geometric primitives with LRU caching.

    Draws on a ``2x`` supersampled alpha surface and downscales via ``smoothscale`` for
    crisp anti-aliased silhouettes, then applies a razor-sharp 1px Graphic Realism frame
    at the target resolution. Rendered surfaces are cached by ``(profile, size, border)``
    for high-throughput 60 FPS board rendering.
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
        """Draws a geometric bust portrait on a supersampled canvas and downscales smoothly."""
        scale = self._supersample
        s = max(48, target_size * scale)
        canvas = pygame.Surface((s, s), pygame.SRCALPHA)

        # 1. Matte backdrop & tactical circular contrast plate
        canvas.fill((*bg_color, 255))
        cx = s * 0.5
        halo_center = _pt(cx, s * 0.52)
        halo_r = int(round(s * 0.42))
        pygame.draw.circle(canvas, COLOR_AVATAR_HALO, halo_center, halo_r)

        ring_color = lerp_color(COLOR_AVATAR_HALO, COLOR_SURFACE_BORDER, 0.55)
        pygame.draw.circle(canvas, ring_color, halo_center, halo_r, width=max(1, scale))

        # Proportions tuned gently per gender while staying cohesive & crisp
        if profile.gender == "male":
            head_rx, head_ry = s * 0.195, s * 0.225
            shoulder_w, shoulder_top, neck_w = s * 0.78, s * 0.69, s * 0.165
        elif profile.gender == "female":
            head_rx, head_ry = s * 0.185, s * 0.218
            shoulder_w, shoulder_top, neck_w = s * 0.68, s * 0.71, s * 0.135
        else:
            head_rx, head_ry = s * 0.190, s * 0.220
            shoulder_w, shoulder_top, neck_w = s * 0.73, s * 0.70, s * 0.150

        head_cy = s * 0.43
        hair_dark = lerp_color(profile.hair_color, COLOR_INK_DARK, 0.28)
        hair_light = lerp_color(profile.hair_color, COLOR_AVATAR_SPECULAR, 0.22)
        skin_shadow = lerp_color(profile.skin_color, COLOR_INK_DARK, 0.20)
        shirt_dark = lerp_color(profile.shirt_color, COLOR_INK_DARK, 0.28)

        # 2. Back hair layer (behind shoulders, neck, and face)
        self._draw_back_hair(
            canvas,
            style=profile.hair_style,
            cx=cx,
            head_cy=head_cy,
            head_rx=head_rx,
            head_ry=head_ry,
            s=s,
            hair_color=profile.hair_color,
            hair_dark=hair_dark,
            accent_color=profile.shirt_accent,
        )

        # 3. Torso, shoulders & geometric shirt/outfit details
        self._draw_outfit(
            canvas,
            style=profile.shirt_style,
            cx=cx,
            shoulder_top=shoulder_top,
            shoulder_w=shoulder_w,
            neck_w=neck_w,
            s=s,
            shirt_color=profile.shirt_color,
            shirt_dark=shirt_dark,
            accent_color=profile.shirt_accent,
            skin_color=profile.skin_color,
        )

        # 4. Neck & chin shadow
        neck_rect = pygame.Rect(
            int(round(cx - neck_w * 0.5)),
            int(round(head_cy + head_ry * 0.68)),
            max(4, int(round(neck_w))),
            int(round(s * 0.19)),
        )
        pygame.draw.rect(
            canvas,
            profile.skin_color,
            neck_rect,
            border_radius=max(2, int(round(neck_w * 0.35))),
        )
        chin_shadow = pygame.Rect(
            int(round(cx - neck_w * 0.52)),
            int(round(head_cy + head_ry * 0.80)),
            max(4, int(round(neck_w * 1.04))),
            max(3, int(round(s * 0.065))),
        )
        pygame.draw.ellipse(canvas, skin_shadow, chin_shadow)

        # High collar overlay wraps neatly over the lower neck
        if profile.shirt_style in ("turtleneck", "hoodie_collar"):
            self._draw_high_collar_overlay(
                canvas,
                style=profile.shirt_style,
                cx=cx,
                shoulder_top=shoulder_top,
                neck_w=neck_w,
                s=s,
                shirt_color=profile.shirt_color,
                shirt_dark=shirt_dark,
                accent_color=profile.shirt_accent,
            )

        # 5. Ears
        ear_w = max(3, int(round(s * 0.068)))
        ear_h = max(4, int(round(s * 0.105)))
        ear_y = int(round(head_cy - ear_h * 0.35))
        for side_sign in (-1, 1):
            ear_x = int(round(cx + side_sign * head_rx * 0.96 - ear_w * 0.5))
            pygame.draw.ellipse(canvas, skin_shadow, pygame.Rect(ear_x, ear_y, ear_w, ear_h))
            inner_ear = pygame.Rect(
                ear_x + max(1, ear_w // 5),
                ear_y + max(1, ear_h // 5),
                max(2, int(round(ear_w * 0.65))),
                max(2, int(round(ear_h * 0.65))),
            )
            pygame.draw.ellipse(canvas, profile.skin_color, inner_ear)

        # 6. Head oval
        head_rect = pygame.Rect(
            int(round(cx - head_rx)),
            int(round(head_cy - head_ry)),
            int(round(head_rx * 2)),
            int(round(head_ry * 2)),
        )
        pygame.draw.ellipse(canvas, profile.skin_color, head_rect)

        # 7. Crisp minimalist facial features
        self._draw_face_features(
            canvas,
            gender=profile.gender,
            cx=cx,
            head_cy=head_cy,
            head_rx=head_rx,
            head_ry=head_ry,
            s=s,
            skin_color=profile.skin_color,
            skin_shadow=skin_shadow,
            brow_color=hair_dark,
        )

        # 8. Front hair / fringe / beanie layer
        self._draw_front_hair(
            canvas,
            style=profile.hair_style,
            cx=cx,
            head_cy=head_cy,
            head_rx=head_rx,
            head_ry=head_ry,
            s=s,
            hair_color=profile.hair_color,
            hair_dark=hair_dark,
            hair_light=hair_light,
            accent_color=profile.shirt_accent,
        )

        if s != target_size:
            final_surf = pygame.transform.smoothscale(canvas, (target_size, target_size))
        else:
            final_surf = canvas

        # 9. Crisp 1px Graphic Realism frame & corner micro-ticks at native resolution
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
        head_rx: float,
        head_ry: float,
        s: int,
        hair_color: ColorRGB,
        hair_dark: ColorRGB,
        accent_color: ColorRGB,
    ) -> None:
        """Draws rear hair silhouettes layered behind the shoulders, neck, and face."""
        if style == "long_straight":
            back_w = head_rx * 2.55
            back_h = s * 0.62
            back_rect = pygame.Rect(
                int(round(cx - back_w * 0.5)),
                int(round(head_cy - head_ry * 1.05)),
                int(round(back_w)),
                int(round(back_h)),
            )
            r_top = int(round(head_rx * 1.2))
            r_bot = int(round(s * 0.08))
            pygame.draw.rect(
                canvas,
                hair_dark,
                back_rect,
                border_top_left_radius=r_top,
                border_top_right_radius=r_top,
                border_bottom_left_radius=r_bot,
                border_bottom_right_radius=r_bot,
            )
            pad_x = max(4, int(round(s * 0.04)))
            pad_y = max(2, int(round(s * 0.02)))
            inner = back_rect.inflate(-pad_x, -pad_y)
            r_in_top = int(round(head_rx * 1.1))
            r_in_bot = int(round(s * 0.06))
            pygame.draw.rect(
                canvas,
                hair_color,
                inner,
                border_top_left_radius=r_in_top,
                border_top_right_radius=r_in_top,
                border_bottom_left_radius=r_in_bot,
                border_bottom_right_radius=r_in_bot,
            )
        elif style in ("bob_cut", "modern_bob"):
            bob_w = head_rx * 2.52
            bob_h = head_ry * 2.25
            bob_rect = pygame.Rect(
                int(round(cx - bob_w * 0.5)),
                int(round(head_cy - head_ry * 1.08)),
                int(round(bob_w)),
                int(round(bob_h)),
            )
            pygame.draw.ellipse(canvas, hair_dark, bob_rect)
            lower_pts = [
                _pt(cx - bob_w * 0.48, head_cy + head_ry * 0.15),
                _pt(cx + bob_w * 0.48, head_cy + head_ry * 0.15),
                _pt(cx + bob_w * 0.40, head_cy + head_ry * 1.18),
                _pt(cx - bob_w * 0.40, head_cy + head_ry * 1.18),
            ]
            pygame.draw.polygon(canvas, hair_color, lower_pts)
        elif style == "wavy_shoulder":
            crown = pygame.Rect(
                int(round(cx - head_rx * 1.25)),
                int(round(head_cy - head_ry * 1.12)),
                int(round(head_rx * 2.50)),
                int(round(head_ry * 2.20)),
            )
            pygame.draw.ellipse(canvas, hair_dark, crown)
            for side_sign in (-1, 1):
                wave_specs = ((0.30, 0.52, 0.48), (0.85, 0.56, 0.50), (1.35, 0.46, 0.44))
                for idx, (dy, rx_mul, ry_mul) in enumerate(wave_specs):
                    wx = cx + side_sign * head_rx * (0.95 + 0.06 * (idx % 2))
                    wy = head_cy + head_ry * dy
                    wave_rect = pygame.Rect(
                        int(round(wx - head_rx * rx_mul)),
                        int(round(wy - head_ry * ry_mul)),
                        int(round(head_rx * rx_mul * 2)),
                        int(round(head_ry * ry_mul * 2)),
                    )
                    pygame.draw.ellipse(
                        canvas,
                        hair_color if idx != 1 else hair_dark,
                        wave_rect,
                    )
        elif style == "high_ponytail":
            tail_rect = pygame.Rect(
                int(round(cx - head_rx * 0.58)),
                int(round(head_cy - head_ry * 1.60)),
                int(round(head_rx * 1.16)),
                int(round(head_ry * 0.96)),
            )
            pygame.draw.ellipse(canvas, hair_dark, tail_rect)
            pad = max(2, int(round(s * 0.03)))
            pygame.draw.ellipse(canvas, hair_color, tail_rect.inflate(-pad, -pad))
            drape_pts = [
                _pt(cx + head_rx * 0.30, head_cy - head_ry * 1.10),
                _pt(cx + head_rx * 1.28, head_cy - head_ry * 0.40),
                _pt(cx + head_rx * 1.15, head_cy + head_ry * 0.65),
                _pt(cx + head_rx * 0.65, head_cy + head_ry * 0.40),
            ]
            pygame.draw.polygon(canvas, hair_dark, drape_pts)
            tie_rect = pygame.Rect(
                int(round(cx - head_rx * 0.36)),
                int(round(head_cy - head_ry * 1.10)),
                int(round(head_rx * 0.72)),
                max(3, int(round(s * 0.045))),
            )
            tie_r = max(2, int(round(s * 0.02)))
            pygame.draw.rect(canvas, accent_color, tie_rect, border_radius=tie_r)
        elif style == "side_swept_bun":
            bun_r = int(round(head_rx * 0.58))
            bun_center = _pt(cx + head_rx * 0.88, head_cy - head_ry * 0.72)
            pygame.draw.circle(canvas, hair_dark, bun_center, bun_r)
            inner_r = max(2, bun_r - max(2, int(round(s * 0.02))))
            pygame.draw.circle(canvas, hair_color, bun_center, inner_r)
            tie_center = _pt(cx + head_rx * 0.65, head_cy - head_ry * 0.62)
            pygame.draw.circle(canvas, accent_color, tie_center, max(2, int(round(s * 0.03))))
        elif style == "medium_layered":
            layer_rect = pygame.Rect(
                int(round(cx - head_rx * 1.22)),
                int(round(head_cy - head_ry * 1.08)),
                int(round(head_rx * 2.44)),
                int(round(head_ry * 2.18)),
            )
            pygame.draw.ellipse(canvas, hair_dark, layer_rect)
            taper = [
                _pt(cx - head_rx * 1.16, head_cy + head_ry * 0.05),
                _pt(cx + head_rx * 1.16, head_cy + head_ry * 0.05),
                _pt(cx + head_rx * 0.92, head_cy + head_ry * 1.24),
                _pt(cx - head_rx * 0.92, head_cy + head_ry * 1.24),
            ]
            pygame.draw.polygon(canvas, hair_color, taper)

    @staticmethod
    def _draw_outfit(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        shoulder_top: float,
        shoulder_w: float,
        neck_w: float,
        s: int,
        shirt_color: ColorRGB,
        shirt_dark: ColorRGB,
        accent_color: ColorRGB,
        skin_color: ColorRGB,
    ) -> None:
        """Draws smooth geometric shoulders and outfit cut details."""
        # Single continuous rounded-top torso silhouette (eliminates corner notches)
        torso_rect = pygame.Rect(
            int(round(cx - shoulder_w * 0.5)),
            int(round(shoulder_top)),
            int(round(shoulder_w)),
            int(round(s - shoulder_top + s * 0.06)),
        )
        shoulder_r = int(round(shoulder_w * 0.36))
        pygame.draw.rect(
            canvas,
            shirt_color,
            torso_rect,
            border_top_left_radius=shoulder_r,
            border_top_right_radius=shoulder_r,
        )
        # Subtle darker upper-shoulder contour for clean separation from backdrop
        pygame.draw.rect(
            canvas,
            shirt_dark,
            torso_rect,
            width=max(1, int(round(s * 0.015))),
            border_top_left_radius=shoulder_r,
            border_top_right_radius=shoulder_r,
        )

        lw = max(1, int(round(s * 0.018)))
        neck_y = shoulder_top + s * 0.03

        if style == "collared_shirt":
            v_pts = [
                _pt(cx - neck_w * 0.62, neck_y),
                _pt(cx + neck_w * 0.62, neck_y),
                _pt(cx, shoulder_top + s * 0.16),
            ]
            pygame.draw.polygon(canvas, accent_color, v_pts)
            for side_sign in (-1, 1):
                collar = [
                    _pt(cx + side_sign * neck_w * 0.65, neck_y - s * 0.01),
                    _pt(cx + side_sign * neck_w * 0.12, shoulder_top + s * 0.14),
                    _pt(cx + side_sign * neck_w * 0.95, shoulder_top + s * 0.13),
                ]
                pygame.draw.polygon(canvas, shirt_dark, collar)
            pygame.draw.line(canvas, shirt_dark, _pt(cx, shoulder_top + s * 0.15), _pt(cx, s), lw)
            btn_r = max(1, int(round(s * 0.014)))
            pygame.draw.circle(canvas, accent_color, _pt(cx, shoulder_top + s * 0.21), btn_r)

        elif style == "tactical_jacket":
            inner_v = [
                _pt(cx - neck_w * 0.62, neck_y),
                _pt(cx + neck_w * 0.62, neck_y),
                _pt(cx, shoulder_top + s * 0.20),
            ]
            pygame.draw.polygon(canvas, accent_color, inner_v)
            for side_sign in (-1, 1):
                lapel = [
                    _pt(cx + side_sign * neck_w * 0.56, neck_y - s * 0.02),
                    _pt(cx + side_sign * neck_w * 1.15, shoulder_top + s * 0.10),
                    _pt(cx + side_sign * neck_w * 0.85, shoulder_top + s * 0.24),
                    _pt(cx + side_sign * neck_w * 0.06, shoulder_top + s * 0.20),
                ]
                pygame.draw.polygon(canvas, shirt_dark, lapel)
            pygame.draw.line(canvas, accent_color, _pt(cx, shoulder_top + s * 0.20), _pt(cx, s), lw)

        elif style == "v_neck_blazer":
            inner_v = [
                _pt(cx - neck_w * 0.58, neck_y),
                _pt(cx + neck_w * 0.58, neck_y),
                _pt(cx, shoulder_top + s * 0.23),
            ]
            pygame.draw.polygon(canvas, accent_color, inner_v)
            for side_sign in (-1, 1):
                lapel = [
                    _pt(cx + side_sign * neck_w * 0.54, neck_y),
                    _pt(cx + side_sign * neck_w * 1.05, shoulder_top + s * 0.14),
                    _pt(cx + side_sign * neck_w * 0.08, shoulder_top + s * 0.25),
                ]
                pygame.draw.polygon(canvas, shirt_dark, lapel)
            pocket = pygame.Rect(
                int(round(cx + shoulder_w * 0.14)),
                int(round(shoulder_top + s * 0.17)),
                int(round(s * 0.08)),
                max(2, int(round(s * 0.024))),
            )
            pygame.draw.rect(canvas, accent_color, pocket)

        elif style == "scoop_blouse":
            scoop_w = neck_w * 1.75
            scoop_h = s * 0.14
            scoop_rect = pygame.Rect(
                int(round(cx - scoop_w * 0.5)),
                int(round(shoulder_top - scoop_h * 0.28)),
                int(round(scoop_w)),
                int(round(scoop_h)),
            )
            pygame.draw.ellipse(canvas, skin_color, scoop_rect)
            pygame.draw.arc(
                canvas,
                accent_color,
                scoop_rect,
                math.pi + 0.22,
                math.tau - 0.22,
                max(2, int(round(s * 0.022))),
            )

        elif style == "lapel_coat":
            inner_rect = pygame.Rect(
                int(round(cx - neck_w * 0.56)),
                int(round(neck_y)),
                int(round(neck_w * 1.12)),
                int(round(s * 0.26)),
            )
            pygame.draw.rect(canvas, accent_color, inner_rect)
            for side_sign in (-1, 1):
                coat_lapel = [
                    _pt(cx + side_sign * neck_w * 0.50, neck_y - s * 0.01),
                    _pt(cx + side_sign * neck_w * 1.32, shoulder_top + s * 0.11),
                    _pt(cx + side_sign * neck_w * 0.90, shoulder_top + s * 0.27),
                    _pt(cx + side_sign * neck_w * 0.20, shoulder_top + s * 0.27),
                ]
                pygame.draw.polygon(canvas, shirt_dark, coat_lapel)

        elif style == "collar_sweater":
            for side_sign in (-1, 1):
                tab = [
                    _pt(cx + side_sign * neck_w * 0.06, shoulder_top + s * 0.09),
                    _pt(cx + side_sign * neck_w * 0.72, neck_y),
                    _pt(cx + side_sign * neck_w * 0.96, shoulder_top + s * 0.11),
                    _pt(cx + side_sign * neck_w * 0.34, shoulder_top + s * 0.15),
                ]
                pygame.draw.polygon(canvas, accent_color, tab)
            seam_y = shoulder_top + s * 0.22
            pygame.draw.line(
                canvas,
                shirt_dark,
                _pt(cx - shoulder_w * 0.34, seam_y),
                _pt(cx + shoulder_w * 0.34, seam_y),
                lw,
            )

        elif style == "hoodie_collar":
            cord_w = max(1, int(round(s * 0.016)))
            tip_r = max(1, int(round(s * 0.015)))
            for side_sign in (-1, 1):
                sx = int(round(cx + side_sign * neck_w * 0.42))
                y0 = int(round(shoulder_top + s * 0.08))
                y1 = int(round(shoulder_top + s * 0.23))
                pygame.draw.line(canvas, accent_color, (sx, y0), (sx, y1), cord_w)
                pygame.draw.circle(canvas, accent_color, (sx, y1), tip_r)

        elif style == "crew_tee":
            crew_w = neck_w * 1.48
            crew_h = s * 0.11
            crew_rect = pygame.Rect(
                int(round(cx - crew_w * 0.5)),
                int(round(shoulder_top - crew_h * 0.25)),
                int(round(crew_w)),
                int(round(crew_h)),
            )
            pygame.draw.ellipse(canvas, skin_color, crew_rect)
            pygame.draw.arc(
                canvas,
                accent_color,
                crew_rect,
                math.pi + 0.18,
                math.tau - 0.18,
                max(2, int(round(s * 0.024))),
            )

    @staticmethod
    def _draw_high_collar_overlay(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        shoulder_top: float,
        neck_w: float,
        s: int,
        shirt_color: ColorRGB,
        shirt_dark: ColorRGB,
        accent_color: ColorRGB,
    ) -> None:
        """Draws turtleneck or hoodie collar rim seated flush over the lower neck."""
        if style == "turtleneck":
            col_w = neck_w * 1.32
            col_h = s * 0.135
            col_rect = pygame.Rect(
                int(round(cx - col_w * 0.5)),
                int(round(shoulder_top - col_h * 0.36)),
                int(round(col_w)),
                int(round(col_h)),
            )
            pygame.draw.rect(
                canvas,
                shirt_dark,
                col_rect,
                border_radius=max(2, int(round(s * 0.03))),
            )
            rib_y = col_rect.centery
            pygame.draw.line(
                canvas,
                shirt_color,
                (col_rect.left + 3, rib_y),
                (col_rect.right - 3, rib_y),
                max(1, int(round(s * 0.015))),
            )
        elif style == "hoodie_collar":
            hood_w = neck_w * 1.65
            hood_h = s * 0.13
            hood_rect = pygame.Rect(
                int(round(cx - hood_w * 0.5)),
                int(round(shoulder_top - hood_h * 0.30)),
                int(round(hood_w)),
                int(round(hood_h)),
            )
            pygame.draw.arc(
                canvas,
                shirt_dark,
                hood_rect,
                math.pi + 0.05,
                math.tau - 0.05,
                max(3, int(round(s * 0.042))),
            )
            pad = max(2, int(round(s * 0.02)))
            pygame.draw.arc(
                canvas,
                accent_color,
                hood_rect.inflate(-pad, -pad),
                math.pi + 0.25,
                math.tau - 0.25,
                max(1, int(round(s * 0.014))),
            )

    @staticmethod
    def _draw_face_features(
        canvas: pygame.Surface,
        *,
        gender: Gender,
        cx: float,
        head_cy: float,
        head_rx: float,
        head_ry: float,
        s: int,
        skin_color: ColorRGB,
        skin_shadow: ColorRGB,
        brow_color: ColorRGB,
    ) -> None:
        """Draws clean, high-contrast eyes, eyebrows, nose shadow, and calm mouth arc."""
        eye_y = int(round(head_cy + head_ry * 0.02))
        eye_dx = head_rx * 0.37
        eye_r = max(2, int(round(s * 0.023)))
        spec_r = max(1, int(round(eye_r * 0.36)))

        for side_sign in (-1, 1):
            ex = int(round(cx + side_sign * eye_dx))
            pygame.draw.circle(canvas, COLOR_AVATAR_FEATURE_DARK, (ex, eye_y), eye_r)
            spec_pos = (ex - max(1, eye_r // 3), eye_y - max(1, eye_r // 3))
            pygame.draw.circle(canvas, COLOR_AVATAR_SPECULAR, spec_pos, spec_r)
            if gender == "female":
                lash_start = (ex + side_sign * eye_r, eye_y - max(1, eye_r // 2))
                lash_end = (
                    ex + side_sign * int(round(eye_r * 1.45)),
                    eye_y - max(1, int(round(eye_r * 0.9))),
                )
                pygame.draw.line(
                    canvas,
                    COLOR_AVATAR_FEATURE_DARK,
                    lash_start,
                    lash_end,
                    max(1, int(round(s * 0.012))),
                )

        brow_y = int(round(head_cy - head_ry * 0.20))
        brow_w = max(4, int(round(head_rx * 0.34)))
        brow_scale = 0.020 if gender == "male" else 0.014 if gender == "female" else 0.017
        brow_thick = max(1, int(round(s * brow_scale)))
        for side_sign in (-1, 1):
            bx = cx + side_sign * eye_dx
            if gender == "female":
                b_rect = pygame.Rect(
                    int(round(bx - brow_w * 0.55)),
                    int(round(brow_y - s * 0.02)),
                    int(round(brow_w * 1.1)),
                    max(4, int(round(s * 0.05))),
                )
                pygame.draw.arc(canvas, brow_color, b_rect, 0.25, math.pi - 0.25, brow_thick)
            else:
                pygame.draw.line(
                    canvas,
                    brow_color,
                    (int(round(bx - brow_w * 0.5)), brow_y),
                    (int(round(bx + brow_w * 0.5)), brow_y),
                    brow_thick,
                )

        nose_y = int(round(head_cy + head_ry * 0.26))
        nose_w = max(3, int(round(head_rx * 0.18)))
        nose_rect = pygame.Rect(
            int(round(cx - nose_w * 0.5)),
            nose_y - max(2, int(round(s * 0.018))),
            nose_w,
            max(4, int(round(s * 0.036))),
        )
        pygame.draw.arc(
            canvas,
            skin_shadow,
            nose_rect,
            math.pi + 0.3,
            math.tau - 0.3,
            max(1, int(round(s * 0.013))),
        )

        mouth_color = lerp_color(skin_color, COLOR_AVATAR_MOUTH, 0.65)
        mouth_w = max(6, int(round(head_rx * 0.46)))
        mouth_h = max(4, int(round(head_ry * 0.18)))
        mouth_rect = pygame.Rect(
            int(round(cx - mouth_w * 0.5)),
            int(round(head_cy + head_ry * 0.42)),
            mouth_w,
            mouth_h,
        )
        pygame.draw.arc(
            canvas,
            mouth_color,
            mouth_rect,
            math.pi + 0.35,
            math.tau - 0.35,
            max(1, int(round(s * 0.016))),
        )

    @staticmethod
    def _draw_front_hair(
        canvas: pygame.Surface,
        *,
        style: str,
        cx: float,
        head_cy: float,
        head_rx: float,
        head_ry: float,
        s: int,
        hair_color: ColorRGB,
        hair_dark: ColorRGB,
        hair_light: ColorRGB,
        accent_color: ColorRGB,
    ) -> None:
        """Draws top crown, fringe, sideburns, or beanie cap layered over the forehead."""
        top_y = head_cy - head_ry

        if style == "beanie_cap":
            for side_sign in (-1, 1):
                tuft = pygame.Rect(
                    int(round(cx + side_sign * head_rx * 0.85 - head_rx * 0.22)),
                    int(round(head_cy - head_ry * 0.45)),
                    int(round(head_rx * 0.44)),
                    int(round(head_ry * 0.55)),
                )
                pygame.draw.ellipse(canvas, hair_color, tuft)
            cap_base = lerp_color(hair_dark, accent_color, 0.45)
            cap_cuff = lerp_color(cap_base, COLOR_AVATAR_SPECULAR, 0.18)
            dome_rect = pygame.Rect(
                int(round(cx - head_rx * 1.10)),
                int(round(top_y - head_ry * 0.28)),
                int(round(head_rx * 2.20)),
                int(round(head_ry * 1.15)),
            )
            pygame.draw.ellipse(canvas, cap_base, dome_rect)
            cuff_rect = pygame.Rect(
                int(round(cx - head_rx * 1.16)),
                int(round(top_y + head_ry * 0.22)),
                int(round(head_rx * 2.32)),
                int(round(head_ry * 0.42)),
            )
            pygame.draw.rect(
                canvas,
                cap_cuff,
                cuff_rect,
                border_radius=max(3, int(round(s * 0.03))),
            )
            rib_step = max(4, int(round(cuff_rect.width / 7)))
            rib_w = max(1, int(round(s * 0.012)))
            for rx_pos in range(cuff_rect.left + rib_step, cuff_rect.right - 2, rib_step):
                pygame.draw.line(
                    canvas,
                    cap_base,
                    (rx_pos, cuff_rect.top + 2),
                    (rx_pos, cuff_rect.bottom - 2),
                    rib_w,
                )
            return

        if style == "buzz":
            buzz_rect = pygame.Rect(
                int(round(cx - head_rx * 1.02)),
                int(round(top_y - head_ry * 0.02)),
                int(round(head_rx * 2.04)),
                int(round(head_ry * 0.92)),
            )
            pygame.draw.ellipse(canvas, hair_color, buzz_rect)
            pygame.draw.arc(
                canvas,
                hair_dark,
                buzz_rect,
                0.22,
                math.pi - 0.22,
                max(1, int(round(s * 0.016))),
            )
            _draw_crown_sheen(canvas, buzz_rect, hair_light, s)
            return

        crown_w = head_rx * 2.18
        crown_h = head_ry * 1.06
        crown_rect = pygame.Rect(
            int(round(cx - crown_w * 0.5)),
            int(round(top_y - head_ry * 0.18)),
            int(round(crown_w)),
            int(round(crown_h)),
        )

        if style == "short_crop":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            sb_r = max(1, int(round(s * 0.015)))
            for side_sign in (-1, 1):
                sb = pygame.Rect(
                    int(round(cx + side_sign * head_rx * 0.88 - head_rx * 0.14)),
                    int(round(head_cy - head_ry * 0.48)),
                    int(round(head_rx * 0.28)),
                    int(round(head_ry * 0.52)),
                )
                pygame.draw.rect(canvas, hair_color, sb, border_radius=sb_r)
            fringe = [
                _pt(cx - head_rx * 0.92, head_cy - head_ry * 0.44),
                _pt(cx + head_rx * 0.92, head_cy - head_ry * 0.54),
                _pt(cx + head_rx * 0.72, head_cy - head_ry * 0.28),
                _pt(cx - head_rx * 0.82, head_cy - head_ry * 0.24),
            ]
            pygame.draw.polygon(canvas, hair_color, fringe)

        elif style == "side_part":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            wave = [
                _pt(cx - head_rx * 0.98, head_cy - head_ry * 0.28),
                _pt(cx - head_rx * 0.48, top_y - head_ry * 0.22),
                _pt(cx + head_rx * 0.92, top_y - head_ry * 0.08),
                _pt(cx + head_rx * 1.05, head_cy - head_ry * 0.34),
                _pt(cx + head_rx * 0.20, head_cy - head_ry * 0.36),
                _pt(cx - head_rx * 0.52, head_cy - head_ry * 0.56),
            ]
            pygame.draw.polygon(canvas, hair_color, wave)
            pygame.draw.line(
                canvas,
                hair_dark,
                _pt(cx - head_rx * 0.50, top_y - head_ry * 0.14),
                _pt(cx - head_rx * 0.54, head_cy - head_ry * 0.50),
                max(1, int(round(s * 0.016))),
            )

        elif style == "fade_quiff":
            quiff_rect = pygame.Rect(
                int(round(cx - head_rx * 0.96)),
                int(round(top_y - head_ry * 0.38)),
                int(round(head_rx * 2.02)),
                int(round(head_ry * 1.05)),
            )
            pygame.draw.ellipse(canvas, hair_color, quiff_rect)
            crest = [
                _pt(cx - head_rx * 0.88, head_cy - head_ry * 0.46),
                _pt(cx - head_rx * 0.25, top_y - head_ry * 0.46),
                _pt(cx + head_rx * 0.95, top_y - head_ry * 0.24),
                _pt(cx + head_rx * 0.82, head_cy - head_ry * 0.42),
            ]
            pygame.draw.polygon(canvas, hair_color, crest)
            crown_rect = quiff_rect

        elif style == "spiky_tactical":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            spikes = [
                _pt(cx - head_rx * 0.96, head_cy - head_ry * 0.38),
                _pt(cx - head_rx * 0.82, top_y - head_ry * 0.26),
                _pt(cx - head_rx * 0.42, top_y - head_ry * 0.08),
                _pt(cx - head_rx * 0.14, top_y - head_ry * 0.38),
                _pt(cx + head_rx * 0.22, top_y - head_ry * 0.10),
                _pt(cx + head_rx * 0.58, top_y - head_ry * 0.32),
                _pt(cx + head_rx * 0.98, head_cy - head_ry * 0.38),
                _pt(cx + head_rx * 0.72, head_cy - head_ry * 0.32),
                _pt(cx - head_rx * 0.72, head_cy - head_ry * 0.32),
            ]
            pygame.draw.polygon(canvas, hair_color, spikes)

        elif style == "long_straight":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            for side_sign in (-1, 1):
                bang = [
                    _pt(cx, top_y - head_ry * 0.08),
                    _pt(cx + side_sign * head_rx * 1.12, head_cy - head_ry * 0.38),
                    _pt(cx + side_sign * head_rx * 1.10, head_cy + head_ry * 0.18),
                    _pt(cx + side_sign * head_rx * 0.86, head_cy - head_ry * 0.15),
                    _pt(cx + side_sign * head_rx * 0.12, head_cy - head_ry * 0.45),
                ]
                pygame.draw.polygon(canvas, hair_color, bang)

        elif style in ("bob_cut", "modern_bob"):
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            fringe_h = head_ry * (0.44 if style == "bob_cut" else 0.40)
            fringe_rect = pygame.Rect(
                int(round(cx - head_rx * 1.02)),
                int(round(top_y + head_ry * 0.12)),
                int(round(head_rx * 2.04)),
                int(round(fringe_h)),
            )
            br = max(2, int(round(s * 0.03)))
            pygame.draw.rect(
                canvas,
                hair_color,
                fringe_rect,
                border_bottom_left_radius=br,
                border_bottom_right_radius=br,
            )
            for side_sign in (-1, 1):
                cheek_lock = [
                    _pt(cx + side_sign * head_rx * 0.88, head_cy - head_ry * 0.45),
                    _pt(cx + side_sign * head_rx * 1.18, head_cy - head_ry * 0.25),
                    _pt(cx + side_sign * head_rx * 1.12, head_cy + head_ry * 0.48),
                    _pt(cx + side_sign * head_rx * 0.88, head_cy + head_ry * 0.28),
                ]
                pygame.draw.polygon(canvas, hair_color, cheek_lock)

        elif style == "high_ponytail":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            for side_sign in (-1, 1):
                wisp = [
                    _pt(cx + side_sign * head_rx * 0.84, head_cy - head_ry * 0.45),
                    _pt(cx + side_sign * head_rx * 1.06, head_cy - head_ry * 0.22),
                    _pt(cx + side_sign * head_rx * 0.94, head_cy + head_ry * 0.18),
                ]
                pygame.draw.polygon(canvas, hair_color, wisp)

        elif style in ("wavy_shoulder", "side_swept_bun"):
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            swoop = [
                _pt(cx - head_rx * 1.06, head_cy - head_ry * 0.30),
                _pt(cx - head_rx * 0.60, top_y - head_ry * 0.15),
                _pt(cx + head_rx * 1.06, head_cy - head_ry * 0.34),
                _pt(cx + head_rx * 0.96, head_cy - head_ry * 0.14),
                _pt(cx - head_rx * 0.32, head_cy - head_ry * 0.44),
                _pt(cx - head_rx * 0.96, head_cy + head_ry * 0.08),
            ]
            pygame.draw.polygon(canvas, hair_color, swoop)

        elif style == "textured_crop":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            for dx_mul in (-0.68, -0.22, 0.24, 0.68):
                tuft = pygame.Rect(
                    int(round(cx + head_rx * dx_mul - head_rx * 0.32)),
                    int(round(head_cy - head_ry * 0.68)),
                    int(round(head_rx * 0.64)),
                    int(round(head_ry * 0.42)),
                )
                pygame.draw.ellipse(canvas, hair_color, tuft)

        elif style == "medium_layered":
            pygame.draw.ellipse(canvas, hair_color, crown_rect)
            for side_sign in (-1, 1):
                wing = [
                    _pt(cx, top_y - head_ry * 0.05),
                    _pt(cx + side_sign * head_rx * 1.12, head_cy - head_ry * 0.34),
                    _pt(cx + side_sign * head_rx * 1.08, head_cy + head_ry * 0.22),
                    _pt(cx + side_sign * head_rx * 0.80, head_cy - head_ry * 0.20),
                    _pt(cx + side_sign * head_rx * 0.15, head_cy - head_ry * 0.42),
                ]
                pygame.draw.polygon(canvas, hair_color, wing)

        else:
            slick_rect = pygame.Rect(
                int(round(cx - head_rx * 1.06)),
                int(round(top_y - head_ry * 0.24)),
                int(round(head_rx * 2.12)),
                int(round(head_ry * 0.96)),
            )
            pygame.draw.ellipse(canvas, hair_color, slick_rect)
            crown_rect = slick_rect

        _draw_crown_sheen(canvas, crown_rect, hair_light, s)


def _draw_crown_sheen(
    canvas: pygame.Surface,
    crown_rect: pygame.Rect,
    sheen_color: ColorRGB,
    s: int,
) -> None:
    """Draws a crisp subtle highlight arc across the upper crown."""
    sheen_rect = crown_rect.inflate(
        -max(4, int(round(crown_rect.width * 0.24))),
        -max(4, int(round(crown_rect.height * 0.24))),
    )
    if sheen_rect.width > 4 and sheen_rect.height > 4:
        pygame.draw.arc(
            canvas,
            sheen_color,
            sheen_rect,
            0.55,
            math.pi - 0.55,
            max(1, int(round(s * 0.015))),
        )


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
