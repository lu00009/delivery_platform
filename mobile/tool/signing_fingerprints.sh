#!/bin/sh
# Prints what to register in Google Cloud Console for Google Sign-In on
# Android: one OAuth client of type "Android" per package name, with the
# SHA-1 of the key that signs that build (SHA-256 shown for Play App Signing
# and App Links).
#
#   tool/signing_fingerprints.sh                      # debug keystore
#   KEYSTORE=upload.jks ALIAS=upload tool/signing_fingerprints.sh
#
# Release builds published through Google Play are re-signed by Play: also
# register the "App signing key certificate" SHA-1 from the Play Console.
set -eu
KEYSTORE=${KEYSTORE:-$HOME/.android/debug.keystore}
ALIAS=${ALIAS:-androiddebugkey}
STOREPASS=${STOREPASS:-android}

if [ ! -f "$KEYSTORE" ]; then
  echo "Keystore not found: $KEYSTORE (build any app once to create the debug keystore)" >&2
  exit 1
fi

echo "Keystore: $KEYSTORE (alias $ALIAS)"
keytool -list -v -keystore "$KEYSTORE" -alias "$ALIAS" -storepass "$STOREPASS" 2>/dev/null |
  grep -E '^\s*(SHA1|SHA256):'
echo
echo "Package names (one Android OAuth client each):"
for app in customer courier merchant; do
  for suffix in .dev .staging ""; do
    echo "  com.adamago.${app}${suffix}"
  done
done
