"""Read design/icons/*.svg and generate the Flutter and React item icon helpers.

An icon file is a 48 x 48 SVG that uses exactly two colors, the CSS variables
``--icon-line`` (the strokes that carry the shape) and ``--icon-accent`` (a
decorative fill). Anything else (hard-coded colors, styles, scripts, text,
images) is refused, so a new drawing cannot break the dark theme.

Standard library only. The parser accepts the small SVG subset below, not
arbitrary XML.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from tokens_common import ICONS_DIR, TokenError

VIEW_BOX = "0 0 48 48"
LINE = "var(--icon-line)"
ACCENT = "var(--icon-accent)"
FALLBACK_KEY = "item-default"

# Cooked dishes: the only icons whose accent is tangerine (design/README.md,
# "60-30-10"). Every other icon uses the softer green `icon-accent-muted`.
HOT_FOOD = frozenset(
    {
        "breakfast",
        "burger",
        "chicken",
        "fasting-food",
        "fish",
        "food-default",
        "injera-combo",
        "kitfo",
        "pasta",
        "pizza",
        "sandwich",
        "shiro-stew",
        "tibs",
    }
)

PAINT = {"fill", "stroke"}
GEOMETRY = {
    "g": set[str](),
    "path": {"d", "fill-rule", "clip-rule"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
    "polyline": {"points"},
    "polygon": {"points"},
}
COMMON = PAINT | {
    "stroke-width",
    "stroke-linecap",
    "stroke-linejoin",
    "opacity",
    "fill-opacity",
    "stroke-opacity",
    "transform",
}
VALUE_RE = re.compile(r"[\w\s.,()+-]*")
KEY_RE = re.compile(r"[a-z]+(-[a-z]+)*")

# Dart sentinels: flutter_svg has no CSS variables, so the helper's ColorMapper
# swaps these two colors for the theme's.
DART_COLORS = {LINE: "#000001", ACCENT: "#000002"}


class _Parser(HTMLParser):
    """Collects the drawing as (indent, tag, attributes, self-closing | None for an end tag)."""

    def __init__(self, name: str) -> None:
        super().__init__(convert_charrefs=True)
        self.name = name
        self.open: list[str] = []
        self.closed = False
        self.nodes: list[tuple[int, str, list[tuple[str, str]], bool | None]] = []
        self.colors: set[str] = set()

    def fail(self, message: str) -> TokenError:
        return TokenError(f"{self.name}: {message}")

    def _start(self, tag: str, raw: list[tuple[str, str | None]], *, empty: bool) -> None:
        attrs = [(k, v or "") for k, v in raw]
        if not self.open:
            # html.parser lowercases attribute names: viewBox is viewbox here.
            if tag != "svg" or self.closed or dict(attrs).get("viewbox") != VIEW_BOX:
                raise self.fail(f'the root must be one <svg viewBox="{VIEW_BOX}">')
            extra = {k for k, _ in attrs} - {"xmlns", "viewbox", "fill"}
            if extra or dict(attrs).get("fill") != "none" or empty:
                raise self.fail('the root takes only xmlns, viewBox and fill="none"')
            self.open.append(tag)
            return
        if tag not in GEOMETRY:
            raise self.fail(f"<{tag}> is not allowed")
        for key, value in attrs:
            if key in PAINT:
                if value not in (LINE, ACCENT, "none"):
                    raise self.fail(f'{key}="{value}": use {LINE}, {ACCENT} or none')
                self.colors.add(value)
            elif key not in COMMON | GEOMETRY[tag]:
                raise self.fail(f"{key} is not allowed on <{tag}>")
            elif not VALUE_RE.fullmatch(value):
                raise self.fail(f'{key}="{value}" is not allowed')
        self.nodes.append((len(self.open), tag, attrs, empty))
        if not empty:
            self.open.append(tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, empty=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, empty=True)

    def handle_endtag(self, tag: str) -> None:
        if not self.open or self.open.pop() != tag:
            raise self.fail(f"unexpected </{tag}>")
        if self.open:
            self.nodes.append((len(self.open), tag, [], None))
        else:
            self.closed = True

    def handle_data(self, data: str) -> None:
        if data.strip():
            raise self.fail("text is not allowed")

    def handle_decl(self, decl: str) -> None:
        raise self.fail("declarations are not allowed")

    def handle_pi(self, data: str) -> None:
        raise self.fail("processing instructions are not allowed")


def parse_icon(name: str, svg: str) -> _Parser:
    parser = _Parser(name)
    parser.feed(svg)
    parser.close()
    if parser.open or not parser.closed:
        raise parser.fail("unclosed element")
    missing = {LINE, ACCENT} - parser.colors
    if missing:
        raise parser.fail(f"must use {' and '.join(sorted(missing))}")
    return parser


def load_icons(directory: Path = ICONS_DIR) -> dict[str, _Parser]:
    """Every icon by key (its file name), sorted; raises TokenError on a bad file."""
    icons = {}
    for path in sorted(directory.glob("*.svg")):
        if not KEY_RE.fullmatch(path.stem):
            raise TokenError(f"{path.name}: name the file <icon-key>.svg in kebab-case")
        icons[path.stem] = parse_icon(path.name, path.read_text(encoding="utf-8"))
    if FALLBACK_KEY not in icons:
        raise TokenError(f"{directory}: {FALLBACK_KEY}.svg is required")
    if unknown := HOT_FOOD - icons.keys():
        raise TokenError(f"HOT_FOOD names icons that do not exist: {sorted(unknown)}")
    return icons


# --------------------------------------------------------------------------- Dart


def _dart_name(key: str) -> str:
    head, *rest = key.split("-")
    return head + "".join(part.capitalize() for part in rest)


def _svg_text(icon: _Parser) -> str:
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VIEW_BOX}" fill="none">']
    for _, tag, attrs, empty in icon.nodes:
        if empty is None:
            out.append(f"</{tag}>")
            continue
        text = "".join(f' {k}="{DART_COLORS.get(v, v)}"' for k, v in attrs)
        out.append(f"<{tag}{text}{'/' if empty else ''}>")
    return "".join(out) + "</svg>"


def build_dart(icons: dict[str, _Parser], header: str) -> str:
    out = [header, "\n", DART_IMPORTS]
    out.append("/// The item icon catalog (`icon_key` in the API).\nenum ItemIconKey {\n")
    for i, (key, icon) in enumerate(icons.items()):
        end = ";" if i == len(icons) - 1 else ","
        hot = "    hotFood: true,\n" if key in HOT_FOOD else ""
        out.append(
            f"  {_dart_name(key)}(\n    '{key}',\n    '{_svg_text(icon)}',\n{hot}  ){end}\n"
        )
    out.append(DART_ENUM_TAIL.replace("FALLBACK", _dart_name(FALLBACK_KEY)))
    out.append(DART_WIDGET)
    return "".join(out)


DART_IMPORTS = """\
import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import 'adamago_tokens.dart';

"""

DART_ENUM_TAIL = """
  const ItemIconKey(this.wire, this._svg, {this.hotFood = false});

  /// The API's `icon_key`.
  final String wire;
  final String _svg;

  /// A cooked dish: the only icons with a tangerine accent.
  final bool hotFood;

  /// The icon for an API `icon_key`. A key this build does not know yet (or
  /// null) is the plain bag.
  static ItemIconKey fromWire(String? wire) => values.firstWhere(
    (ItemIconKey key) => key.wire == wire,
    orElse: () => FALLBACK,
  );
}

"""

DART_WIDGET = """\
/// Paints the two placeholder colors of the bundled SVGs in theme colors.
@immutable
class _ItemIconColors extends ColorMapper {
  const _ItemIconColors({required this.line, required this.accent});

  final Color line;
  final Color accent;

  @override
  Color substitute(
    String? id,
    String elementName,
    String attributeName,
    Color color,
  ) => switch (color.toARGB32()) {
    0xFF000001 => line,
    0xFF000002 => accent,
    _ => color,
  };

  @override
  bool operator ==(Object other) =>
      other is _ItemIconColors && other.line == line && other.accent == accent;

  @override
  int get hashCode => Object.hash(line, accent);
}

/// An item icon in its circle: 64 in the category row, 40 in lists and chips.
///
/// Colors follow the theme. [selected] fills the circle (make the label bold
/// too); [enabled] false (closed, unavailable) fades the whole icon to 40 %.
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
    final bool? selected = this.selected;
    final Widget plain = _layer(
      background: c.iconBg,
      line: c.iconLine,
      accent: iconKey.hotFood ? c.iconAccent : c.iconAccentMuted,
      label: semanticLabel,
    );
    return Opacity(
      opacity: enabled ? 1 : 0.4,
      child: selected == null
          ? plain
          // The selected look fades in over the plain one. Both are always
          // there, so no drawing has to load during the fade.
          : Stack(
              children: <Widget>[
                plain,
                AnimatedOpacity(
                  opacity: selected ? 1 : 0,
                  duration: MediaQuery.maybeDisableAnimationsOf(context) ?? false
                      ? Duration.zero
                      : fade,
                  child: _layer(
                    background: c.iconSelectedBg,
                    line: c.iconSelectedLine,
                    accent: iconKey.hotFood
                        ? c.iconAccent
                        : c.iconSelectedLine.withValues(alpha: 0.25),
                  ),
                ),
              ],
            ),
    );
  }

  Widget _layer({
    required Color background,
    required Color line,
    required Color accent,
    String? label,
  }) => Container(
    width: size,
    height: size,
    alignment: Alignment.center,
    decoration: circle
        ? BoxDecoration(color: background, shape: BoxShape.circle)
        : null,
    child: SvgPicture.string(
      iconKey._svg,
      width: size * 0.75,
      height: size * 0.75,
      colorMapper: _ItemIconColors(line: line, accent: accent),
      semanticsLabel: label,
      excludeFromSemantics: label == null,
    ),
  );
}
"""


# --------------------------------------------------------------------------- React


def _jsx_name(attribute: str) -> str:
    head, *rest = attribute.split("-")
    return head + "".join(part.capitalize() for part in rest)


def build_tsx(icons: dict[str, _Parser], header: str) -> str:
    out = [header, "\n", 'import type { CSSProperties, ReactNode } from "react";\n\n']
    out.append("const ICONS = {\n")
    for key, icon in icons.items():
        out.append(f"  {json.dumps(key)}: (\n    <>\n")
        for depth, tag, attrs, empty in icon.nodes:
            pad = "  " * (depth + 2)
            if empty is None:
                out.append(f"{pad}</{tag}>\n")
                continue
            text = "".join(f" {_jsx_name(k)}={json.dumps(v)}" for k, v in attrs)
            out.append(f"{pad}<{tag}{text}{' /' if empty else ''}>\n")
        out.append("    </>\n  ),\n")
    out.append("} as const satisfies Record<string, ReactNode>;\n\n")
    hot = "".join(f"  {json.dumps(key)},\n" for key in icons if key in HOT_FOOD)
    out.append("/** Cooked dishes: the only icons with a tangerine accent. */\n")
    out.append(f"const HOT_FOOD: ReadonlySet<string> = new Set([\n{hot}]);\n\n")
    out.append(TSX_COMPONENT.replace("FALLBACK", json.dumps(FALLBACK_KEY)))
    return "".join(out)


TSX_COMPONENT = """\
/** The item icon catalog (`icon_key` in the API). */
export type ItemIconKey = keyof typeof ICONS;

export const ITEM_ICON_KEYS = Object.keys(ICONS) as ItemIconKey[];

/** Whether this build has a drawing for an API `icon_key`. */
export function isItemIconKey(key: string): key is ItemIconKey {
  return Object.hasOwn(ICONS, key);
}

export interface ItemIconProps {
  /** An API `icon_key`. One this build does not know yet shows the plain bag. */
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

/** An item icon in its circle. Colors follow the theme through CSS variables. */
export function ItemIcon({
  iconKey,
  size = 40,
  selected = false,
  disabled = false,
  label,
  className,
}: ItemIconProps) {
  const key = isItemIconKey(iconKey) ? iconKey : FALLBACK;
  const hot = HOT_FOOD.has(key);
  const colors = {
    ...(hot
      ? {}
      : {
          "--icon-accent": selected
            ? "rgb(var(--ag-color-icon-selected-line-rgb) / 0.25)"
            : "var(--ag-color-icon-accent-muted)",
        }),
    ...(selected ? { "--icon-line": "var(--ag-color-icon-selected-line)" } : {}),
  } as CSSProperties;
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
        backgroundColor: selected ? "var(--ag-color-icon-selected-bg)" : "var(--ag-color-icon-bg)",
        opacity: disabled ? 0.4 : undefined,
      }}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      <svg viewBox="0 0 48 48" width={size * 0.75} height={size * 0.75} fill="none" style={colors} aria-hidden>
        {ICONS[key]}
      </svg>
    </span>
  );
}
"""
