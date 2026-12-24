"""Automatic item icons: which icon stands in for a product without a photo.

``IconKey`` is the fixed catalog shared with the clients (through the OpenAPI
schema) and with ``design/icons/<icon_key>.svg``. A design test fails when the
two lists differ.

A product's icon is the first of:

1. the merchant's own choice (``products.icon_key``);
2. a keyword in the product's name, then in its menu section's name;
3. its platform category's icon;
4. the default of the merchant's category.

Keywords live in ``icon_keywords.json``, per icon and language. To extend it,
add words there: matching ignores case and compares whole words, so list
plurals and other forms. The longest keyword wins ("chocolate cake" beats
"chocolate"); of two equally long ones the later wins, because English and
Amharic put the dish last ("Cheese Burger" is a burger).
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.modules.merchants.models import MerchantCategory

ICON_KEY_MAX_LENGTH = 32
KEYWORDS_FILE = Path(__file__).with_name("icon_keywords.json")


class IconKey(StrEnum):
    # Food
    BURGER = "burger"
    PIZZA = "pizza"
    INJERA_COMBO = "injera-combo"
    TIBS = "tibs"
    KITFO = "kitfo"
    SHIRO_STEW = "shiro-stew"
    CHICKEN = "chicken"
    FISH = "fish"
    PASTA = "pasta"
    SANDWICH = "sandwich"
    SALAD = "salad"
    BREAKFAST = "breakfast"
    FASTING_FOOD = "fasting-food"
    CAKE_DESSERT = "cake-dessert"
    BAKERY_BREAD = "bakery-bread"
    ICE_CREAM = "ice-cream"
    COFFEE = "coffee"
    JUICE = "juice"
    SOFT_DRINK = "soft-drink"
    WATER = "water"
    # Groceries
    FRUITS = "fruits"
    VEGETABLES = "vegetables"
    GRAINS_TEFF = "grains-teff"
    DAIRY = "dairy"
    EGGS = "eggs"
    BUTCHER_MEAT = "butcher-meat"
    OIL_SPICES = "oil-spices"
    SNACKS = "snacks"
    CLEANING = "cleaning"
    PERSONAL_CARE = "personal-care"
    BABY_CARE = "baby-care"
    # Pharmacy
    MEDICINE_OTC = "medicine-otc"
    VITAMINS = "vitamins"
    FIRST_AID = "first-aid"
    HYGIENE = "hygiene"
    # Send a package
    ENVELOPE = "envelope"
    BOX_SMALL = "box-small"
    BOX_MEDIUM = "box-medium"
    BOX_LARGE = "box-large"
    # Fallbacks
    FOOD_DEFAULT = "food-default"
    GROCERY_DEFAULT = "grocery-default"
    PHARMACY_DEFAULT = "pharmacy-default"
    ITEM_DEFAULT = "item-default"


MERCHANT_CATEGORY_DEFAULTS: dict[MerchantCategory, IconKey] = {
    MerchantCategory.FOOD: IconKey.FOOD_DEFAULT,
    MerchantCategory.GROCERY_SHOP: IconKey.GROCERY_DEFAULT,
    MerchantCategory.PHARMACY: IconKey.PHARMACY_DEFAULT,
}


@dataclass(frozen=True)
class ProductIcon:
    icon_key: IconKey  # what customers see
    suggested: IconKey  # what it would be without the merchant's own choice


def _words(text: str) -> tuple[str, ...]:
    """The words of ``text``, case-folded. Anything but letters and digits separates words."""
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def load_keywords(path: Path = KEYWORDS_FILE) -> dict[tuple[str, ...], IconKey]:
    """Keyword (as words) -> icon. Raises ValueError on an unknown icon or a conflicting keyword."""
    keywords: dict[tuple[str, ...], IconKey] = {}
    for raw_key, languages in json.loads(path.read_text(encoding="utf-8")).items():
        icon = IconKey(raw_key)
        for keyword in (k for words in languages.values() for k in words):
            words = _words(keyword)
            if not words:
                raise ValueError(f"{raw_key}: empty keyword {keyword!r}")
            if keywords.setdefault(words, icon) is not icon:
                raise ValueError(f"{keyword!r} is listed for {keywords[words]} and {raw_key}")
    return keywords


_KEYWORDS = load_keywords()
_MAX_KEYWORD_WORDS = max(len(words) for words in _KEYWORDS)


def match_icon(text: str) -> IconKey | None:
    """The icon of the longest keyword in ``text``; the later one of two equally long."""
    words = _words(text)
    best: IconKey | None = None
    best_rank = (0, 0)
    for start in range(len(words)):
        for end in range(start + 1, min(start + _MAX_KEYWORD_WORDS, len(words)) + 1):
            icon = _KEYWORDS.get(words[start:end])
            rank = (len(" ".join(words[start:end])), end)
            if icon is not None and rank > best_rank:
                best, best_rank = icon, rank
    return best


def product_icon(
    *,
    chosen: IconKey | None,
    product_name: str,
    section_name: str,
    category_icon: IconKey | None,
    merchant_category: MerchantCategory,
) -> ProductIcon:
    suggested = (
        match_icon(product_name)
        or match_icon(section_name)
        or category_icon
        or MERCHANT_CATEGORY_DEFAULTS[merchant_category]
    )
    return ProductIcon(icon_key=chosen or suggested, suggested=suggested)


def suggest_category_icon(names: tuple[str, ...], merchant_category: MerchantCategory) -> IconKey:
    """An icon for a platform category from its names, the first that matches."""
    for name in names:
        if icon := match_icon(name):
            return icon
    return MERCHANT_CATEGORY_DEFAULTS[merchant_category]


def order_item_icon(snapshot: IconKey | None, product_name: str) -> IconKey:
    """An order line's stored icon; lines placed before icons existed go by their name."""
    return snapshot or match_icon(product_name) or IconKey.ITEM_DEFAULT
