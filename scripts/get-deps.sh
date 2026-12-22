#!/usr/bin/env bash
# Build cobfront at a pinned commit into deps/. Needs git and cargo.
set -euo pipefail
sha=a9465c345e4954381b3d42b26b77f76dacd946d0   # main, 2026-12-21
cd "$(dirname "$0")/.."
mkdir -p deps
[ -d deps/cobfront ] || git clone -q https://github.com/cobolverse/cobfront deps/cobfront
git -C deps/cobfront checkout -q "$sha"
cargo build --release --manifest-path deps/cobfront/Cargo.toml
echo "deps/cobfront/target/release/cobfront is ready"
