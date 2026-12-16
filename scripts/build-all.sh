#!/bin/sh
# Build every reference backend (Rust, TypeScript, Java; JS and Python need no build).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
"$ROOT/examples/rust/build.sh"
(cd "$ROOT/examples/typescript" && npm ci && npm run build)
(cd "$ROOT/examples/java" && mvn -q package)
echo "all backends built"
