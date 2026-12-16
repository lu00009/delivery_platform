#!/usr/bin/env python3
"""Fail if any required token pair is below WCAG 2.2 AA contrast.

Usage:
    python3 design/tokens/scripts/check_contrast.py [--tokens FILE] [--pairs FILE]

Reads the token file (design/tokens/adamago.json) and the list of required
pairs (design/tokens/contrast-pairs.json), prints every ratio, and exits 1 if
any pair is below its minimum in any theme it applies to.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from tokens_common import (
    PAIRS_FILE,
    THEMES,
    TOKENS_FILE,
    TokenError,
    contrast_ratio,
    load_json,
    load_tokens,
)

ALLOWED_MINIMUMS = (3, 4.5, 7)


def check(tokens: dict[str, Any], pairs: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Return (report lines, failure lines)."""
    colors = tokens["color"]
    report: list[str] = []
    failures: list[str] = []
    for i, pair in enumerate(pairs):
        fg, bg, minimum = pair.get("fg"), pair.get("bg"), pair.get("min")
        themes = pair.get("themes", list(THEMES))
        label = f"pair {i + 1} ({fg} on {bg})"
        if fg not in colors or bg not in colors:
            failures.append(f"{label}: unknown token")
            continue
        if minimum not in ALLOWED_MINIMUMS:
            failures.append(f"{label}: min must be one of {ALLOWED_MINIMUMS}")
            continue
        if not themes or any(t not in THEMES for t in themes):
            failures.append(f"{label}: themes must be a non-empty subset of {THEMES}")
            continue
        for theme in themes:
            ratio = contrast_ratio(colors[fg][theme], colors[bg][theme])
            ok = ratio >= minimum
            line = (
                f"{'PASS' if ok else 'FAIL'}  {theme:<5}  {fg:>14} on {bg:<14} "
                f"{ratio:6.2f}:1  (min {minimum}:1)  {colors[fg][theme]} on {colors[bg][theme]}"
            )
            report.append(line)
            if not ok:
                failures.append(line)
    return report, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--tokens", type=Path, default=TOKENS_FILE)
    parser.add_argument("--pairs", type=Path, default=PAIRS_FILE)
    args = parser.parse_args(argv)

    try:
        tokens = load_tokens(args.tokens)
        pairs = load_json(args.pairs).get("pairs")
    except (OSError, ValueError) as exc:  # TokenError and JSONDecodeError are ValueErrors
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not isinstance(pairs, list) or not pairs:
        print(f"error: {args.pairs}: 'pairs' must be a non-empty list", file=sys.stderr)
        return 1

    report, failures = check(tokens, pairs)
    print("\n".join(report))
    if failures:
        print(f"\n{len(failures)} pair(s) below WCAG 2.2 AA:", file=sys.stderr)
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(f"\nAll {len(report)} checks meet WCAG 2.2 AA.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except TokenError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
