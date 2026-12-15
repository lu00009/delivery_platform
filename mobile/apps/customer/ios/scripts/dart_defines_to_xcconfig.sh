#!/bin/sh
# Scheme pre-action: writes the values of --dart-define-from-file (passed by
# Flutter as DART_DEFINES, a comma-separated list of base64 "KEY=value") to
# Flutter/DartDefines.xcconfig, so Info.plist and the bundle ID can use them.
# Only keys without "//" are exported (xcconfig treats "//" as a comment).
set -eu
OUT="${SRCROOT}/Flutter/DartDefines.xcconfig"
: > "$OUT"
for item in $(echo "${DART_DEFINES:-}" | tr ',' ' '); do
  pair=$(echo "$item" | base64 --decode)
  key=${pair%%=*}
  value=${pair#*=}
  case "$key" in
    FLAVOR | APP_NAME | APP_ID_SUFFIX | GOOGLE_IOS_CLIENT_ID | GOOGLE_IOS_REVERSED_CLIENT_ID | GOOGLE_MAPS_API_KEY)
      echo "$key=$value" >> "$OUT" ;;
  esac
done
