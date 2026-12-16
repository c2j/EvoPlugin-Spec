#!/bin/sh
# Build the Rust reference backend into examples/rust/bin/ (gitignored).
set -e
cd "$(dirname "$0")"
cargo build --release
mkdir -p bin
cp target/release/evobuddy-ext-workbench-example bin/
echo "built bin/evobuddy-ext-workbench-example"
