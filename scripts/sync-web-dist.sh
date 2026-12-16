#!/bin/sh
# Copy the built shared frontend (web/dist) into every example's workbench.web_dir.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ ! -f "$ROOT/web/dist/index.html" ]; then
  echo "web/dist missing — run: (cd web && npm ci && npm run build)" >&2
  exit 1
fi
for dir in "$ROOT"/examples/*/; do
  rm -rf "$dir/web-dist"
  cp -R "$ROOT/web/dist" "$dir/web-dist"
done
echo "synced web/dist into examples/*/web-dist"
