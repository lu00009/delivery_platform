"""Unit tests for the token scripts. Run: python3 -m unittest discover -s design/tokens/tests"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_tokens  # noqa: E402
import check_contrast  # noqa: E402
import item_icons  # noqa: E402
from tokens_common import (  # noqa: E402
    DESIGN_DIR,
    PAIRS_FILE,
    TokenError,
    contrast_ratio,
    load_json,
    load_tokens,
    validate,
)


def quiet(fn, *args):  # type: ignore[no-untyped-def]
    """Call fn, swallowing its stdout/stderr."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*args)


class ContrastMathTest(unittest.TestCase):
    def test_black_on_white_is_21(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#000000", "#FFFFFF"), 21.0, places=6)

    def test_same_color_is_1(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#059669", "#059669"), 1.0, places=6)

    def test_symmetric(self) -> None:
        self.assertEqual(contrast_ratio("#0F172A", "#F8FAFC"), contrast_ratio("#F8FAFC", "#0F172A"))

    def test_not_rounded_up(self) -> None:
        # #777777 on white is 4.478:1; rounding to one decimal would wrongly pass 4.5.
        ratio = contrast_ratio("#777777", "#FFFFFF")
        self.assertLess(ratio, 4.5)
        self.assertGreater(ratio, 4.47)

    def test_rejects_bad_hex(self) -> None:
        with self.assertRaises(TokenError):
            contrast_ratio("#FFF", "#FFFFFF")


class ValidationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tokens = load_tokens()

    def test_real_tokens_are_valid(self) -> None:
        validate(self.tokens)

    def test_missing_dark_value(self) -> None:
        bad = copy.deepcopy(self.tokens)
        del bad["color"]["primary"]["dark"]
        with self.assertRaisesRegex(TokenError, r"color\.primary\.dark"):
            validate(bad)

    def test_bad_hex(self) -> None:
        bad = copy.deepcopy(self.tokens)
        bad["color"]["text"]["light"] = "brown"
        with self.assertRaisesRegex(TokenError, r"color\.text\.light"):
            validate(bad)

    def test_spacing_off_grid(self) -> None:
        bad = copy.deepcopy(self.tokens)
        bad["spacing"].append(10)
        with self.assertRaisesRegex(TokenError, "spacing"):
            validate(bad)

    def test_reports_every_error(self) -> None:
        bad = copy.deepcopy(self.tokens)
        bad["color"]["text"]["light"] = "x"
        bad["radius"]["card"] = -1
        with self.assertRaises(TokenError) as ctx:
            validate(bad)
        self.assertIn("color.text.light", str(ctx.exception))
        self.assertIn("radius", str(ctx.exception))


class CheckContrastTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tokens = load_tokens()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name: str, data: object) -> Path:
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_real_tokens_pass(self) -> None:
        self.assertEqual(quiet(check_contrast.main, []), 0)

    def test_required_pairs_are_listed(self) -> None:
        listed = {(p["fg"], p["bg"], p["min"]) for p in load_json(PAIRS_FILE)["pairs"]}
        required = {
            ("text", "bg", 4.5),
            ("text", "surface", 4.5),
            ("text-secondary", "bg", 4.5),
            ("on-action", "action", 4.5),
            ("action", "surface", 4.5),
            ("on-primary-soft", "primary-soft", 4.5),
            ("on-accent", "accent", 4.5),
            ("accent-text", "surface", 4.5),
            ("success", "surface", 4.5),
            ("warning", "surface", 4.5),
            ("error", "surface", 4.5),
            ("info", "surface", 4.5),
            ("primary", "surface", 3),
            ("icon-line", "icon-bg", 3),
            ("icon-selected-line", "icon-selected-bg", 3),
        }
        self.assertLessEqual(required, listed)
        both = [p for p in load_json(PAIRS_FILE)["pairs"] if (p["fg"], p["bg"], p["min"]) in required]
        self.assertTrue(all("themes" not in p for p in both), "required pairs apply to both themes")

    def test_failing_pair_exits_1(self) -> None:
        bad = copy.deepcopy(self.tokens)
        bad["color"]["text-secondary"]["dark"] = "#3A3A3A"  # ~1.7:1 on the dark bg
        args = ["--tokens", str(self.write("tokens.json", bad))]
        self.assertEqual(quiet(check_contrast.main, args), 1)

    def test_failing_only_in_one_theme_is_reported(self) -> None:
        pairs = [{"fg": "accent", "bg": "surface", "min": 3}]  # 2.80:1 in light only
        _, failures = check_contrast.check(self.tokens, pairs)
        self.assertEqual(len(failures), 1)
        self.assertIn("light", failures[0])

    def test_unknown_token_fails(self) -> None:
        pairs = self.write("pairs.json", {"pairs": [{"fg": "nope", "bg": "bg", "min": 4.5}]})
        self.assertEqual(quiet(check_contrast.main, ["--pairs", str(pairs)]), 1)

    def test_invalid_minimum_fails(self) -> None:
        _, failures = check_contrast.check(self.tokens, [{"fg": "text", "bg": "bg", "min": 2}])
        self.assertEqual(len(failures), 1)


class BuildTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tokens = load_tokens()

    def test_committed_outputs_are_up_to_date(self) -> None:
        self.assertEqual(quiet(build_tokens.main, ["--check"]), 0)

    def test_deterministic(self) -> None:
        self.assertEqual(build_tokens.build_dart(self.tokens), build_tokens.build_dart(self.tokens))
        self.assertEqual(build_tokens.build_css(self.tokens), build_tokens.build_css(self.tokens))

    def test_names(self) -> None:
        self.assertEqual(build_tokens.camel("surface-2"), "surface2")
        self.assertEqual(build_tokens.camel("text-secondary"), "textSecondary")
        self.assertEqual(build_tokens.kebab("bodySmall"), "body-small")
        self.assertEqual(build_tokens.rem(14), "0.875rem")

    def test_dart_contains_every_color_in_both_themes(self) -> None:
        dart = build_tokens.build_dart(self.tokens)
        for name, value in self.tokens["color"].items():
            for theme in ("light", "dark"):
                self.assertIn(
                    f"    {build_tokens.camel(name)}: Color(0xFF{value[theme][1:].upper()}),", dart
                )
        for cls in ("AdamaGoColors", "AdamaGoText", "AdamaGoSpace", "AdamaGoRadius", "AdamaGoTheme"):
            self.assertIn(f"class {cls}", dart)

    def test_dart_ethiopic_line_heights(self) -> None:
        dart = build_tokens.build_dart(self.tokens)
        self.assertIn("static const TextStyle bodyEthiopic", dart)
        self.assertIn("height: 26 / 16,", dart)
        self.assertIn("height: 22 / 14,", dart)

    def test_dart_shadow_alpha(self) -> None:
        # 0.08 * 255 = 20.4 -> 0x14
        self.assertIn("color: Color(0x140F172A),", build_tokens.build_dart(self.tokens))

    def test_css_has_light_dark_and_system_dark(self) -> None:
        css = build_tokens.build_css(self.tokens)
        self.assertIn("--ag-color-primary: #059669;", css)
        self.assertIn('[data-theme="dark"] {', css)
        self.assertIn("@media (prefers-color-scheme: dark)", css)
        self.assertIn(':root:not([data-theme="light"])', css)
        self.assertEqual(css.count("--ag-color-primary: #10B981;"), 2)
        self.assertIn(":lang(am)", css)
        # Set in every theme block, so a nested data-theme changes the icons too.
        self.assertEqual(css.count("--icon-line: var(--ag-color-icon-line);"), 3)
        self.assertEqual(css.count("--icon-accent: var(--ag-color-icon-accent);"), 3)

    def test_tailwind_uses_css_variables(self) -> None:
        preset = build_tokens.build_tailwind(self.tokens)
        self.assertIn('"primary": \'rgb(var(--ag-color-primary-rgb) / <alpha-value>)\'', preset)
        self.assertIn('"4": \'var(--ag-space-16)\'', preset)
        self.assertIn("module.exports", preset)

    def test_readme_markers_required(self) -> None:
        with self.assertRaises(TokenError):
            build_tokens.build_readme(self.tokens, "no markers here")


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none">
  <path fill="var(--icon-accent)" d="M8 8h32v32H8z"/>
  <g stroke="var(--icon-line)" stroke-width="2"><circle cx="24" cy="24" r="9"/></g>
</svg>"""


class ItemIconsTest(unittest.TestCase):
    def test_the_icons_are_the_api_catalog(self) -> None:
        # Exported from the backend's IconKey; CI keeps the file current (web job).
        openapi = load_json(DESIGN_DIR.parent / "web/packages/api-client/openapi.json")
        keys = openapi["components"]["schemas"]["IconKey"]["enum"]
        self.assertEqual(set(item_icons.load_icons()), set(keys))

    def test_accepts_the_two_variables(self) -> None:
        item_icons.parse_icon("ok.svg", SVG)

    def test_refuses_anything_else(self) -> None:
        for old, new in (
            ("var(--icon-line)", "#0F172A"),
            ("var(--icon-line)", "black"),
            ("var(--icon-line)", "var(--icon-accent)"),
            ("var(--icon-accent)", "none"),
            ("0 0 48 48", "0 0 24 24"),
            ('fill="none"', 'fill="none" style="color:red"'),
            ("<circle", '<circle style="fill:red"'),
            ("<circle", '<circle onclick="x()"'),
            ("<circle", "<script></script><circle"),
            ("<circle", "<text>Hi</text><circle"),
            ("<circle", '<circle transform="url(#x)"'),
            ("</g>", ""),
            ("</svg>", ""),
            ("</svg>", "</svg><svg></svg>"),
        ):
            with self.subTest(new=new), self.assertRaises(TokenError):
                item_icons.parse_icon("bad.svg", SVG.replace(old, new, 1))

    def test_generated_files_have_every_icon(self) -> None:
        icons = item_icons.load_icons()
        dart, tsx = item_icons.build_dart(icons, ""), item_icons.build_tsx(icons, "")
        for key in icons:
            self.assertIn(f"    '{key}',\n", dart)
            self.assertIn(f'  "{key}": (', tsx)
        self.assertNotIn("var(--", dart)
        self.assertIn('strokeWidth="2"', tsx)
        self.assertEqual(dart.count("hotFood: true,"), len(item_icons.HOT_FOOD))
        self.assertIn('  "burger",\n', tsx)
        self.assertNotIn('  "vitamins",\n', tsx)
        self.assertNotIn("stroke-width", tsx)


if __name__ == "__main__":
    unittest.main()
