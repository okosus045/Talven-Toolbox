#!/usr/bin/env bash
# Explicit build/test only. No package installation, no automatic network.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ $# -lt 1 || $# -gt 2 ]]; then echo "Usage: tools/build-one.sh MODULE [build|test]" >&2; exit 2; fi
name="$1"; mode="${2:-build}"
[[ "$mode" == build || "$mode" == test ]] || exit 2
[[ "$name" =~ ^[A-Za-z0-9._-]+$ && "$name" != "." && "$name" != ".." ]] || exit 2
if [[ ! -x "$root/toolbox" ]]; then echo 'Build the root catalog first: make' >&2; exit 2; fi
rel="$("$root/toolbox" --root "$root" path "$name")"
kind="$("$root/toolbox" --root "$root" kind "$name")"
src="$root/$rel"
build="$root/.toolbox-build/${rel##*/}"
case "$kind" in
  cargo)
    command -v cargo >/dev/null || { echo "Install Rust/Cargo yourself first." >&2; exit 3; }
    cargo "$mode" --manifest-path "$src/Cargo.toml" --target-dir "$build" --offline --locked
    ;;
  cmake)
    command -v cmake >/dev/null || { echo "Install CMake and a compiler first." >&2; exit 3; }
    cmake -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release
    cmake --build "$build" --config Release
    if [[ "$mode" == test ]]; then ctest --test-dir "$build" --build-config Release --output-on-failure; fi
    ;;
  python)
    echo "Python module kept unchanged. Read $rel/README.md for original requirements and test commands; nothing installed or executed."
    ;;
  *) echo "Read $rel/README.md for manual build steps." ;;
esac
