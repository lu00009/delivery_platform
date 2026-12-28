#!/usr/bin/env python3
"""Draw design/icons/<icon_key>.webp, one realistic picture per item icon key.

    python3 -m venv /tmp/art && /tmp/art/bin/pip install numpy pillow
    /tmp/art/bin/python design/item-art/build_item_art.py [icon-key ...]

Most pictures are Microsoft's Fluent Emoji in their 3D style (MIT, see
design/icons/LICENSE.txt), alone or arranged together. They are downloaded
from a pinned commit. Ethiopian dishes, which that set lacks, are drawn by
dishes.py. Run `make tokens` after adding a key.
"""

from __future__ import annotations

import os
import ssl
import sys
from concurrent.futures import ProcessPoolExecutor
from http.client import HTTPSConnection
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

os.environ.setdefault("OMP_NUM_THREADS", "1")

import dishes  # noqa: E402
from PIL import Image  # noqa: E402

COMMIT = "1ffb34c752ecf5d402f04cfb4b392c77f57c54bc"
HOST = "raw.githubusercontent.com"
ASSETS = f"/microsoft/fluentui-emoji/{COMMIT}/assets"
OUT = Path(__file__).resolve().parent.parent / "icons"
SIZE = 256
CANVAS = 512

# (emoji, size, left, top, degrees counter-clockwise), back to front, on a 512 canvas.
Piece = tuple[str, int, int, int, int]

ART: dict[str, str | list[Piece]] = {
    "baby-care": "Baby bottle",
    "bakery-bread": "Bread",
    "box-large": [("Package", 512, 0, 0, 0)],
    "box-medium": [("Package", 400, 56, 56, 0)],
    "box-small": [("Package", 290, 111, 111, 0)],
    "breakfast": "Cooking",
    "burger": "Hamburger",
    "butcher-meat": "Cut of meat",
    "cake-dessert": "Shortcake",
    "chicken": "Poultry leg",
    "cleaning": [("Bucket", 390, 0, 30, 0), ("Sponge", 250, 250, 245, 0)],
    "coffee": "Hot beverage",
    "dairy": [("Glass of milk", 400, -20, 30, 0), ("Cheese wedge", 270, 235, 215, 0)],
    "eggs": [("Egg", 370, 170, 20, -12), ("Egg", 370, -20, 110, 8)],
    "envelope": "Envelope",
    "first-aid": "Adhesive bandage",
    "fish": "Fish",
    "food-default": "Fork and knife with plate",
    "fruits": [
        ("Grapes", 290, 215, 5, 0),
        ("Banana", 300, 0, 30, 0),
        ("Red apple", 270, 130, 225, 0),
    ],
    "grains-teff": "Sheaf of rice",
    "hygiene": "Soap",
    "ice-cream": "Soft ice cream",
    "item-default": "Shopping bags",
    "juice": "Beverage box",
    "medicine-otc": "Pill",
    "oil-spices": [
        ("Salt", 340, -40, 20, 0),
        ("Hot pepper", 330, 185, 20, 0),
        ("Garlic", 240, 130, 260, 0),
    ],
    "pasta": "Spaghetti",
    "personal-care": "Lotion bottle",
    "pharmacy-default": [("Adhesive bandage", 340, 10, 10, 90), ("Pill", 350, 150, 150, 0)],
    "pizza": "Pizza",
    "salad": "Green salad",
    "sandwich": "Sandwich",
    "snacks": "Popcorn",
    "soft-drink": "Cup with straw",
    "vegetables": [
        ("Leafy green", 320, 175, 0, 0),
        ("Carrot", 340, 0, 40, 0),
        ("Tomato", 260, 200, 240, 0),
    ],
    "vitamins": [("Tangerine", 370, 10, 0, 0), ("Pill", 270, 235, 235, 0)],
    "water": "Droplet",
}
DISHES = {
    "fasting-food": dishes.fasting_food,
    "injera-combo": dishes.injera_combo,
    "kitfo": dishes.kitfo,
    "shiro-stew": dishes.shiro_stew,
    "tibs": dishes.tibs,
}
KEYS = sorted([*ART, *DISHES, "grocery-default"])


def emoji(name: str) -> Image.Image:
    file = name.lower().replace(" ", "_") + "_3d.png"
    # The rule is about Python before 3.4.3, which did not verify certificates.
    # nosemgrep: python.lang.security.audit.httpsconnection-detected.httpsconnection-detected
    connection = HTTPSConnection(HOST, timeout=30, context=ssl.create_default_context())
    try:
        connection.request("GET", f"{ASSETS}/{quote(name)}/3D/{file}")
        response = connection.getresponse()
        body = response.read()
    finally:
        connection.close()
    if response.status != 200:
        raise RuntimeError(f"{name}: HTTP {response.status} from {HOST}")
    return Image.open(BytesIO(body)).convert("RGBA")


def arrange(pieces: list[Piece]) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS))
    for name, size, left, top, degrees in pieces:
        piece = emoji(name).resize((size, size), Image.Resampling.LANCZOS)
        if degrees:
            piece = piece.rotate(degrees, resample=Image.Resampling.BICUBIC)
        layer = Image.new("RGBA", (CANVAS, CANVAS))
        layer.paste(piece, (left, top))
        canvas.alpha_composite(layer)
    return canvas


def grocery_basket() -> Image.Image:
    """A basket with food between its handle and its rim."""
    canvas = Image.new("RGBA", (CANVAS, CANVAS))
    basket = emoji("Basket").resize((400, 400), Image.Resampling.LANCZOS)
    canvas.alpha_composite(basket, (56, 112))
    canvas.alpha_composite(
        arrange(
            [
                ("Leafy green", 220, 50, 90, 12),
                ("Red apple", 175, 285, 130, -8),
                ("Bread", 215, 150, 60, 6),
            ]
        )
    )
    rim = 142
    canvas.alpha_composite(basket.crop((0, rim, 400, 400)), (56, 112 + rim))
    return canvas


def draw(key: str) -> Image.Image:
    if key == "grocery-default":
        return grocery_basket()
    if key in DISHES:
        return DISHES[key]()
    art = ART[key]
    return emoji(art) if isinstance(art, str) else arrange(art)


def save(key: str) -> None:
    picture = draw(key)
    if not key.startswith("box-"):  # the three boxes differ only in size
        picture = picture.crop(picture.getbbox())
        side = max(picture.size)
        square = Image.new("RGBA", (side, side))
        square.paste(picture, ((side - picture.width) // 2, (side - picture.height) // 2))
        picture = square
    picture = picture.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    picture.save(OUT / f"{key}.webp", quality=88, method=6)


def main(keys: list[str]) -> int:
    if unknown := set(keys) - set(KEYS):
        print(f"no picture for {sorted(unknown)}", file=sys.stderr)
        return 1
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(save, keys or KEYS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
