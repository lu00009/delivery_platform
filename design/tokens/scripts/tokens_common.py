"""Shared helpers for the AdamaGo token scripts: loading, validation, contrast.

Standard library only, so the scripts run anywhere Python 3.12 runs, without
network access or a virtualenv.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

TOKENS_DIR = Path(__file__).resolve().parent.parent
DESIGN_DIR = TOKENS_DIR.parent
TOKENS_FILE = TOKENS_DIR / "adamago.json"
PAIRS_FILE = TOKENS_DIR / "contrast-pairs.json"
ICONS_DIR = DESIGN_DIR / "icons"
BUILD_DIR = TOKENS_DIR / "build"
README_FILE = DESIGN_DIR / "README.md"

THEMES = ("light", "dark")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
RGBA_RE = re.compile(
    r"^rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(0|1|0?\.\d+)\s*\)$"
)
STYLE_KEYS = ("size", "lineHeight", "weight")


class TokenError(ValueError):
    """The token file is malformed."""


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise TokenError(f"{path}: top level must be an object")
    return data


def load_tokens(path: Path = TOKENS_FILE) -> dict[str, Any]:
    tokens = load_json(path)
    validate(tokens)
    return tokens


def validate(tokens: dict[str, Any]) -> None:
    """Raise TokenError with every problem found, not just the first."""
    errors: list[str] = []

    colors = tokens.get("color")
    if not isinstance(colors, dict) or not colors:
        errors.append("color: missing or empty")
        colors = {}
    for name, value in colors.items():
        if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)*", name):
            errors.append(f"color.{name}: name must be kebab-case")
        if not isinstance(value, dict):
            errors.append(f"color.{name}: must be an object with light and dark")
            continue
        for theme in THEMES:
            hex_value = value.get(theme)
            if not isinstance(hex_value, str) or not HEX_RE.match(hex_value):
                errors.append(f"color.{name}.{theme}: expected #RRGGBB, got {hex_value!r}")

    typography = tokens.get("typography", {})
    families = typography.get("families", {})
    for key in ("display", "body", "ethiopic"):
        fam = families.get(key)
        if not isinstance(fam, dict) or not all(k in fam for k in ("family", "flutter", "file")):
            errors.append(f"typography.families.{key}: needs family, flutter and file")
    styles = typography.get("styles", {})
    if not styles:
        errors.append("typography.styles: missing or empty")
    for name, style in styles.items():
        for key in STYLE_KEYS:
            if not isinstance(style.get(key), int) or style[key] <= 0:
                errors.append(f"typography.styles.{name}.{key}: positive integer required")
        if style.get("family") not in families:
            errors.append(f"typography.styles.{name}.family: unknown family {style.get('family')!r}")
        weight = style.get("weight")
        if isinstance(weight, int) and (weight % 100 or not 100 <= weight <= 900):
            errors.append(f"typography.styles.{name}.weight: must be 100..900 in steps of 100")

    spacing = tokens.get("spacing")
    if not isinstance(spacing, list) or not spacing or not all(
        isinstance(v, int) and v > 0 and v % 4 == 0 for v in spacing
    ):
        errors.append("spacing: list of positive multiples of 4 required")

    radius = tokens.get("radius")
    if not isinstance(radius, dict) or not all(
        isinstance(v, int) and v >= 0 for v in radius.values()
    ):
        errors.append("radius: object of non-negative integers required")

    shadows = tokens.get("shadow")
    if not isinstance(shadows, dict) or not shadows:
        errors.append("shadow: missing or empty")
        shadows = {}
    for name, shadow in shadows.items():
        if not RGBA_RE.match(str(shadow.get("color", ""))):
            errors.append(f"shadow.{name}.color: expected rgba(r, g, b, a)")
        for key in ("x", "y", "blur", "spread"):
            if not isinstance(shadow.get(key), int):
                errors.append(f"shadow.{name}.{key}: integer required")

    if errors:
        raise TokenError("invalid tokens:\n  " + "\n  ".join(errors))


def hex_to_rgb(hex_value: str) -> tuple[int, int, int]:
    if not HEX_RE.match(hex_value):
        raise TokenError(f"not a #RRGGBB color: {hex_value!r}")
    h = hex_value[1:]
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def parse_rgba(value: str) -> tuple[int, int, int, float]:
    match = RGBA_RE.match(value)
    if not match:
        raise TokenError(f"not an rgba() color: {value!r}")
    r, g, b, a = match.groups()
    return int(r), int(g), int(b), float(a)


def relative_luminance(hex_value: str) -> float:
    """WCAG 2.2 relative luminance (sRGB)."""

    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in hex_to_rgb(hex_value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 2.2 contrast ratio, 1.0 to 21.0. Not rounded: 4.499 fails 4.5."""
    a, b = relative_luminance(fg), relative_luminance(bg)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)
