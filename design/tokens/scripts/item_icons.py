"""Check design/icons/*.webp and generate the Flutter and React item icon helpers.

An icon file is a square, transparent WebP picture named after its key. The
pictures keep their own colors in both themes; only the circle behind them
follows the theme.

Standard library only: this reads the WebP header, not the picture.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tokens_common import ICONS_DIR, TokenError

SIZE = 256  # px; the largest icon on screen is 96 dp of picture
MAX_BYTES = 40_000
FALLBACK_KEY = "item-default"
KEY_RE = re.compile(r"[a-z]+(-[a-z]+)*")


def check_picture(name: str, data: bytes) -> None:
    """Raise TokenError unless `data` is a SIZE x SIZE WebP with transparency."""

    def fail(message: str) -> TokenError:
        return TokenError(f"{name}: {message}")

    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise fail("not a WebP file")
    if int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise fail("the file is cut off")
    if data[12:16] == b"VP8X":
        alpha = bool(data[20] & 0x10)
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
    elif data[12:16] == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        width, height = (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        alpha = bool(bits >> 28 & 1)
    else:  # plain VP8 has no transparency
        raise fail("needs a transparent background")
    if not alpha:
        raise fail("needs a transparent background")
    if (width, height) != (SIZE, SIZE):
        raise fail(f"is {width} x {height}, must be {SIZE} x {SIZE}")
    if len(data) > MAX_BYTES:
        raise fail(f"is {len(data)} bytes, at most {MAX_BYTES} are allowed")


def load_icons(directory: Path = ICONS_DIR) -> list[str]:
    """Every icon key (its file name), sorted; raises TokenError on a bad file."""
    keys = []
    for path in sorted(directory.glob("*.webp")):
        if not KEY_RE.fullmatch(path.stem):
            raise TokenError(f"{path.name}: name the file <icon-key>.webp in kebab-case")
        check_picture(path.name, path.read_bytes())
        keys.append(path.stem)
    if FALLBACK_KEY not in keys:
        raise TokenError(f"{directory}: {FALLBACK_KEY}.webp is required")
    return keys


def _camel(key: str) -> str:
    head, *rest = key.split("-")
    return head + "".join(part.capitalize() for part in rest)


# --------------------------------------------------------------------------- Dart


def build_dart(keys: list[str], header: str) -> str:
    out = [header, "\n", DART_IMPORTS]
    out.append("/// The item icon catalog (`icon_key` in the API).\nenum ItemIconKey {\n")
    out.append(",\n".join(f"  {_camel(key)}('{key}')" for key in keys) + ";\n")
    out.append(DART_ENUM_TAIL.replace("FALLBACK", _camel(FALLBACK_KEY)))
    out.append(DART_WIDGET)
    return "".join(out)


DART_IMPORTS = """\
import 'package:flutter/material.dart';

import 'adamago_tokens.dart';

"""

DART_ENUM_TAIL = """
  const ItemIconKey(this.wire);

  /// The API's `icon_key`.
  final String wire;

  /// The picture, bundled by this package.
  AssetImage get image =>
      AssetImage('assets/item_icons/$wire.webp', package: 'core');

  /// The icon for an API `icon_key`. A key this build does not know yet (or
  /// null) is the shopping bags.
  static ItemIconKey fromWire(String? wire) => values.firstWhere(
    (ItemIconKey key) => key.wire == wire,
    orElse: () => FALLBACK,
  );
}

"""

DART_WIDGET = """\
/// An item icon, a realistic picture in a circle: 64 in the category row, 40
/// in lists and chips.
///
/// The circle follows the theme, the picture does not. [selected] fills the
/// circle (make the label bold too); [enabled] false (closed, unavailable)
/// fades the whole icon to 40 %.
class ItemIcon extends StatelessWidget {
  const ItemIcon(
    this.iconKey, {
    super.key,
    this.size = 40,
    this.selected,
    this.enabled = true,
    this.circle = true,
    this.semanticLabel,
  });

  /// The color fade between not selected and selected.
  static const Duration fade = Duration(milliseconds: 150);

  final ItemIconKey iconKey;

  /// Diameter of the circle.
  final double size;

  /// Null for an icon that cannot be selected.
  final bool? selected;
  final bool enabled;

  /// False leaves the circle out, on a surface that already is one.
  final bool circle;

  /// Leave null when the item's name is beside the icon.
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final AdamaGoColors c = AdamaGoColors.of(context);
    final Widget picture = Image(
      image: iconKey.image,
      width: size * 0.75,
      height: size * 0.75,
      filterQuality: FilterQuality.medium,
      semanticLabel: semanticLabel,
      excludeFromSemantics: semanticLabel == null,
    );
    return Opacity(
      opacity: enabled ? 1 : 0.4,
      child: AnimatedContainer(
        duration: MediaQuery.maybeDisableAnimationsOf(context) ?? false
            ? Duration.zero
            : fade,
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: circle
            ? BoxDecoration(
                color: selected ?? false ? c.iconSelectedBg : c.surface2,
                shape: BoxShape.circle,
              )
            : null,
        child: picture,
      ),
    );
  }
}
"""


# --------------------------------------------------------------------------- React


def build_tsx(keys: list[str], header: str) -> str:
    # The apps compile this file too, before Next.js has written their next-env.d.ts.
    out = [header, '\n/// <reference types="next/image-types/global" />\n\n']
    out.extend(f'import {_camel(key)} from "./item-icons/{key}.webp";\n' for key in keys)
    out.append("\nconst ICONS = {\n")
    out.extend(f"  {json.dumps(key)}: {_camel(key)},\n" for key in keys)
    out.append("} as const;\n\n")
    out.append(TSX_COMPONENT.replace("FALLBACK", json.dumps(FALLBACK_KEY)))
    return "".join(out)


TSX_COMPONENT = """\
/** The item icon catalog (`icon_key` in the API). */
export type ItemIconKey = keyof typeof ICONS;

export const ITEM_ICON_KEYS = Object.keys(ICONS) as ItemIconKey[];

/** Whether this build has a picture for an API `icon_key`. */
export function isItemIconKey(key: string): key is ItemIconKey {
  return Object.hasOwn(ICONS, key);
}

/** Next.js imports a picture as an object, Vite (the unit tests) as its URL. */
function urlOf(picture: string | { src: string }): string {
  return typeof picture === "string" ? picture : picture.src;
}

export interface ItemIconProps {
  /** An API `icon_key`. One this build does not know yet shows the shopping bags. */
  iconKey: string;
  /** Diameter of the circle in px: 64 in the category row, 40 in lists and chips. */
  size?: number;
  /** Fills the circle; make the label bold too. */
  selected?: boolean;
  /** Closed or unavailable: the whole icon at 40 % opacity. */
  disabled?: boolean;
  /** Leave out when the item's name is beside the icon. */
  label?: string;
  className?: string;
}

/** An item icon, a realistic picture in a circle. Only the circle follows the theme. */
export function ItemIcon({
  iconKey,
  size = 40,
  selected = false,
  disabled = false,
  label,
  className,
}: ItemIconProps) {
  const key = isItemIconKey(iconKey) ? iconKey : FALLBACK;
  return (
    <span
      // The class only carries the color fade (packages/ui styles.css).
      className={className ? `ag-item-icon ${className}` : "ag-item-icon"}
      style={{
        display: "inline-flex",
        flexShrink: 0,
        alignItems: "center",
        justifyContent: "center",
        width: size,
        height: size,
        borderRadius: "50%",
        backgroundColor: selected ? "var(--ag-color-icon-selected-bg)" : "var(--ag-color-surface-2)",
        opacity: disabled ? 0.4 : undefined,
      }}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      {/* Lazy also keeps React from preloading every icon on the page. */}
      <img src={urlOf(ICONS[key])} alt="" width={size * 0.75} height={size * 0.75} loading="lazy" decoding="async" />
    </span>
  );
}
"""
