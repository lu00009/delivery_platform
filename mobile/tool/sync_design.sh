#!/bin/sh
# Copy the generated design tokens and the bundled fonts from design/ into
# packages/core. With --check, change nothing and exit 1 if they differ.
#   design/tokens/build/adamago_tokens.dart -> packages/core/lib/src/theme/adamago_tokens.dart
#   design/tokens/build/adamago_item_icons.dart -> packages/core/lib/src/theme/adamago_item_icons.dart
#   design/icons/*                          -> packages/core/assets/item_icons/*
#   design/fonts/<Family>/*                 -> packages/core/lib/fonts/<Family>/*
set -eu
cd "$(dirname "$0")/.."
DESIGN=../design
CORE=packages/core/lib
check=0
[ "${1:-}" = "--check" ] && check=1
status=0

sync() { # src dst
  if [ "$check" = 1 ]; then
    if ! cmp -s "$1" "$2"; then
      echo "out of date: $2 (run: melos run sync:design)" >&2
      status=1
    fi
  else
    mkdir -p "$(dirname "$2")"
    cp "$1" "$2"
  fi
}

sync "$DESIGN/tokens/build/adamago_tokens.dart" "$CORE/src/theme/adamago_tokens.dart"
sync "$DESIGN/tokens/build/adamago_item_icons.dart" "$CORE/src/theme/adamago_item_icons.dart"
for f in "$DESIGN"/icons/*.webp "$DESIGN"/icons/LICENSE.txt; do
  sync "$f" "packages/core/assets/item_icons/${f##*/}"
done
for f in "$DESIGN"/fonts/*/*; do
  sync "$f" "$CORE/fonts/${f#"$DESIGN"/fonts/}"
done
[ "$check" = 1 ] && [ "$status" = 0 ] && echo "packages/core matches design/."
exit "$status"
