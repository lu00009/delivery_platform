#!/usr/bin/env python3
"""Draw the launcher icons and splash images of the three apps.

Usage:
    python3 design/app-icon/build_app_icons.py

Emerald (`primary`, light) background with the white logo mark: a map pin with
an "A". The courier and merchant apps carry a small label badge. The mark is a
PLACEHOLDER until the designer delivers the final logo: replace `draw_mark`.

Needs Pillow (`pip install pillow`); run by hand, not in CI. Writes into
mobile/apps/<app>/{android,ios}; the files are committed.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
COLORS = json.loads((ROOT / "design/tokens/adamago.json").read_text(encoding="utf-8"))["color"]
FONT = ROOT / "design/fonts/PlusJakartaSans/PlusJakartaSans[wght].ttf"

EMERALD = COLORS["primary"]["light"]
WHITE = COLORS["on-action"]["light"]
LABEL_TEXT = COLORS["on-primary-soft"]["light"]

APPS = {"customer": None, "courier": "COURIER", "merchant": "MERCHANT"}

# Android densities: scale of 1 dp.
DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
SCALE = 4  # supersampling


def font(size: float, weight: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(FONT), round(size))
    face.set_variation_by_axes([weight])
    return face


def draw_mark(size: int, label: str | None, *, height: float) -> Image.Image:
    """The white mark, centred on a transparent square; `height` is its share."""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    h = s * height
    pin_h = h * (0.76 if label else 1)
    top = (s - h) / 2
    r = pin_h * 0.39
    cx, cy = s / 2, top + r
    tip = top + pin_h
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WHITE)
    # Tangents from the tip to the circle close the pin.
    dist = tip - cy
    ty = cy + r * r / dist
    tx = r * (1 - (r / dist) ** 2) ** 0.5
    d.polygon([(cx - tx, ty), (cx + tx, ty), (cx, tip)], fill=WHITE)
    # The "A" is cut out, so it shows whatever is behind the mark.
    cut = Image.new("L", (s, s), 0)
    ImageDraw.Draw(cut).text((cx, cy), "A", font=font(r * 1.45, 800), fill=255, anchor="mm")
    img.paste((0, 0, 0, 0), mask=cut)
    if label:
        box_h = h * 0.19
        box_w = h * 0.98
        y = top + h - box_h
        d.rounded_rectangle((cx - box_w / 2, y, cx + box_w / 2, y + box_h), box_h / 2, fill=WHITE)
        d.text((cx, y + box_h / 2), label, font=font(box_h * 0.7, 800), fill=LABEL_TEXT, anchor="mm")
    return img.resize((size, size), Image.Resampling.LANCZOS)


def icon(size: int, label: str | None, *, rounded: bool) -> Image.Image:
    """The whole icon: a full square (iOS rounds it) or a rounded one."""
    base = Image.new("RGBA", (size * SCALE,) * 2, (0, 0, 0, 0) if rounded else EMERALD)
    if rounded:
        edge = size * SCALE - 1
        ImageDraw.Draw(base).rounded_rectangle((0, 0, edge, edge), edge * 0.2, fill=EMERALD)
    base = base.resize((size, size), Image.Resampling.LANCZOS)
    base.alpha_composite(draw_mark(size, label, height=0.68))
    return base


def save(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def main() -> None:
    for app, label in APPS.items():
        res = ROOT / f"mobile/apps/{app}/android/app/src/main/res"
        for density, scale in DENSITIES.items():
            folder = res / f"mipmap-{density}"
            save(icon(round(48 * scale), label, rounded=True), folder / "ic_launcher.png")
            # Adaptive icons are 108 dp; launchers may crop to the middle 66 dp.
            foreground = draw_mark(round(108 * scale), label, height=0.46)
            save(foreground, folder / "ic_launcher_foreground.png")
            splash = draw_mark(round(144 * scale), label, height=0.9)
            save(splash, res / f"drawable-{density}/splash_mark.png")
        assets = ROOT / f"mobile/apps/{app}/ios/Runner/Assets.xcassets"
        contents = json.loads((assets / "AppIcon.appiconset/Contents.json").read_text())
        for image in contents["images"]:
            points = float(image["size"].split("x")[0])
            px = round(points * int(image["scale"].rstrip("x")))
            # The App Store refuses an icon with an alpha channel.
            flat = icon(px, label, rounded=False).convert("RGB")
            save(flat, assets / "AppIcon.appiconset" / image["filename"])
        for scale in (1, 2, 3):
            suffix = "" if scale == 1 else f"@{scale}x"
            mark = draw_mark(144 * scale, label, height=0.9)
            save(mark, assets / f"LaunchImage.imageset/LaunchImage{suffix}.png")
        print(f"{app}: launcher icons and splash written")


if __name__ == "__main__":
    main()
