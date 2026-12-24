#!/usr/bin/env bash
# Cài Maestro đúng bản đã ghim (MAESTRO_VERSION, MAESTRO_SHA256 trong .github/workflows/mobile-*.yml).
set -euo pipefail
zip="$RUNNER_TEMP/maestro.zip"
curl -fsSL --retry 3 -o "$zip" "https://github.com/mobile-dev-inc/maestro/releases/download/cli-$MAESTRO_VERSION/maestro.zip"
echo "$MAESTRO_SHA256  $zip" | shasum -a 256 -c -
unzip -q "$zip" -d "$RUNNER_TEMP"
echo "$RUNNER_TEMP/maestro/bin" >> "$GITHUB_PATH"
