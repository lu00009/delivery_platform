#!/bin/sh
# dart format over hand-written Dart files only (generated code is excluded).
#   tool/format.sh          format in place
#   tool/format.sh --check  exit 1 if any file would change (CI)
set -eu
cd "$(dirname "$0")/.."
files=$(find apps packages -name '*.dart' \
  -not -name '*.g.dart' -not -name '*.freezed.dart' \
  -not -path '*/l10n/gen/*' -not -path '*/.dart_tool/*' -not -path '*/build/*' \
  -not -path '*/lib/src/theme/adamago_tokens.dart' \
  -not -path '*/lib/src/theme/adamago_item_icons.dart')
if [ "${1:-}" = "--check" ]; then
  # shellcheck disable=SC2086
  dart format --output=none --set-exit-if-changed $files
else
  # shellcheck disable=SC2086
  dart format $files
fi
