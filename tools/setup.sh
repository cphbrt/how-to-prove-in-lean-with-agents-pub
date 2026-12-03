#!/usr/bin/env bash
# Set-up on macOS or Linux: Lean's toolchain manager, Mathlib's prebuilt files, a first build.
# Safe to run again; it skips what is already done and then needs no network. Needs git, curl and python3.
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in git curl python3; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool. Install it first (see docs/1-setup.md), then run this again."; exit 1; }
done
if ! command -v lake >/dev/null && [ ! -x "$HOME/.elan/bin/lake" ]; then
  echo "Installing elan, Lean's toolchain manager: downloading and running Lean's official installer from elan.lean-lang.org…"
  curl https://elan.lean-lang.org/elan-init.sh -sSf | sh -s -- -y --default-toolchain none
fi
export PATH="$HOME/.elan/bin:$PATH"
if [ ! -d .lake/packages/mathlib/.lake/build/lib ]; then
  echo "Fetching Mathlib's prebuilt files (a few minutes)…"
  lake exe cache get
fi
echo "Building this project…"
lake build
# The small example that ships with the template shows the gate working. It may have been deleted by now.
if [ -f sources/example/claims.txt ] && [ -d Papers/Example ]; then
  python3 tools/check.py example
fi
echo "Set-up complete."
