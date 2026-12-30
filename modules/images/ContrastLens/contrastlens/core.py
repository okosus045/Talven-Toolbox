from __future__ import annotations

import colorsys
import math
import re
from dataclasses import asdict, dataclass

THRESHOLDS = {
    "AA normal": 4.5,
    "AA large": 3.0,
    "AAA normal": 7.0,
    "AAA large": 4.5,
}
MAX_PALETTE = 24


@dataclass(frozen=True)
class Color:
    red: int
    green: int
    blue: int

    def __post_init__(self):
        if any(isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= 255
               for c in (self.red, self.green, self.blue)):
            raise ValueError("RGB channels must be integers from 0 to 255.")

    @property
    def hex(self):
        return f"#{self.red:02X}{self.green:02X}{self.blue:02X}"

    @property
    def rgb01(self):
        return self.red / 255, self.green / 255, self.blue / 255


@dataclass
class Contrast:
    foreground: str
    background: str
    ratio: float
    foreground_luminance: float
    background_luminance: float
    passes: dict[str, bool]

    def as_dict(self):
        return asdict(self)


@dataclass
class Alternative:
    color: str
    direction: str
    ratio: float
    lightness_distance: float
    hue_preserved: bool


@dataclass
class Suggestions:
    adjustable: str
    target: float
    original_ratio: float
    alternatives: list[Alternative]
    attainable: bool
    best_possible_color: str
    best_possible_ratio: float

    def as_dict(self):
        return asdict(self)


def parse_hex(text: str) -> Color:
    value = text.strip().removeprefix("#")
    if len(value) not in (3, 6) or not re.fullmatch(r"[0-9a-fA-F]+", value):
        raise ValueError("Enter an opaque RGB hex color such as #345 or #336699 (alpha is not supported).")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return Color(*(int(value[i:i+2], 16) for i in (0, 2, 4)))


def luminance(color: Color) -> float:
    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    red, green, blue = (linear(c) for c in color.rgb01)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def ratio(a: Color, b: Color) -> float:
    first, second = sorted((luminance(a), luminance(b)), reverse=True)
    return (first + 0.05) / (second + 0.05)


def assess(foreground: Color, background: Color) -> Contrast:
    observed = ratio(foreground, background)
    return Contrast(foreground.hex, background.hex, observed,
                    luminance(foreground), luminance(background),
                    {name: observed >= threshold for name, threshold in THRESHOLDS.items()})


def quantize(rgb):
    return Color(*(max(0, min(255, int(c * 255 + 0.5))) for c in rgb))


def hue_close(original: Color, candidate: Color) -> bool:
    h1, _, s1 = colorsys.rgb_to_hls(*original.rgb01)
    h2, _, s2 = colorsys.rgb_to_hls(*candidate.rgb01)
    if s1 == 0:
        return s2 == 0  # an original gray has no hue
    if s2 == 0:
        return False  # black/white endpoint does not retain hue
    return min(abs(h1 - h2), 1 - abs(h1 - h2)) * 360 <= 3.0


def suggest(foreground: Color, background: Color, target: float = 4.5, adjustable: str = "foreground") -> Suggestions:
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target) or not 1 <= target <= 21:
        raise ValueError("Target contrast must be between 1 and 21.")
    if adjustable not in {"foreground", "background"}:
        raise ValueError("Adjust foreground or background.")
    source, fixed = (foreground, background) if adjustable == "foreground" else (background, foreground)
    original_ratio = ratio(source, fixed)
    endpoints = [Color(0, 0, 0), Color(255, 255, 255)]
    best = max(endpoints, key=lambda color: ratio(color, fixed))
    best_ratio = ratio(best, fixed)
    attainable = best_ratio >= target
    if original_ratio >= target:
        return Suggestions(adjustable, float(target), original_ratio,
                           [Alternative(source.hex, "unchanged", original_ratio, 0.0, True)],
                           True, best.hex, best_ratio)
    if not attainable:
        return Suggestions(adjustable, float(target), original_ratio, [], False, best.hex, best_ratio)

    hue, source_lightness, saturation = colorsys.rgb_to_hls(*source.rgb01)
    # Explore a bounded HSL lightness path. Actual rounded 8-bit RGB candidates
    # are checked against the exact target; never claim an approximate pass.
    candidates = {}
    for step in range(2049):
        lightness = step / 2048
        color = quantize(colorsys.hls_to_rgb(hue, lightness, saturation))
        actual_ratio = ratio(color, fixed)
        distance = abs(lightness - source_lightness)
        if actual_ratio < target or color == source:
            continue
        direction = "darker" if lightness < source_lightness else "lighter"
        previous = candidates.get(direction)
        candidate = Alternative(color.hex, direction, actual_ratio, distance, hue_close(source, color))
        if previous is None or (not candidate.hue_preserved, distance, color.hex) < (not previous.hue_preserved, previous.lightness_distance, previous.color):
            candidates[direction] = candidate
    # Black/white endpoints are present in the search; the guard explains
    # theoretically reachable targets even when every intermediate color fails.
    choices = sorted(candidates.values(), key=lambda c: (not c.hue_preserved, c.lightness_distance, c.color))
    return Suggestions(adjustable, float(target), original_ratio, choices, bool(choices), best.hex, best_ratio)


def parse_palette(text: str) -> list[Color]:
    parts = [part for part in re.split(r"[,;\s]+", text.strip()) if part]
    if not 2 <= len(parts) <= MAX_PALETTE:
        raise ValueError(f"Enter between 2 and {MAX_PALETTE} palette colors.")
    return [parse_hex(part) for part in parts]


def palette_matrix(colors: list[Color], target: float = 4.5):
    if not 2 <= len(colors) <= MAX_PALETTE:
        raise ValueError(f"Palette must have between 2 and {MAX_PALETTE} colors.")
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target) or not 1 <= target <= 21:
        raise ValueError("Target contrast must be between 1 and 21.")
    matrix = []
    levels = [luminance(c) for c in colors]
    for first in levels:
        row = []
        for second in levels:
            observed = (max(first, second) + 0.05) / (min(first, second) + 0.05)
            row.append({"ratio": observed, "passes": observed >= target})
        matrix.append(row)
    return {"colors": [color.hex for color in colors], "target": float(target), "matrix": matrix}


def format_report(assessment: Contrast, alternatives: Suggestions | None = None):
    lines = [f"Foreground: {assessment.foreground}  Background: {assessment.background}",
             f"Contrast ratio: {assessment.ratio:.3f}:1 (decisions use unrounded ratio)"]
    lines.extend(f"{name}: {'PASS' if passed else 'FAIL'} (minimum {THRESHOLDS[name]:g}:1)" for name, passed in assessment.passes.items())
    if alternatives is not None:
        lines.append(f"Adjust {alternatives.adjustable} · Target {alternatives.target:g}:1")
        if not alternatives.attainable:
            lines.append(f"Target unavailable with the other color fixed. Best endpoint: {alternatives.best_possible_color} ({alternatives.best_possible_ratio:.3f}:1).")
        for choice in alternatives.alternatives:
            lines.append(f"{choice.color} · {choice.direction} · {choice.ratio:.3f}:1 · "
                         + ("approx. hue retained" if choice.hue_preserved else "hue not retained"))
    lines.append("Opaque sRGB pair only; not a full WCAG conformance assessment.")
    return "\n".join(lines)
