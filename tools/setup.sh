#!/usr/bin/env bash
# Set-up on macOS or Linux: Lean's toolchain manager, Mathlib's prebuilt files, a first build.
# Safe to run again; it skips what is already done and then needs no network. Needs git, curl and python3.
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in git curl python3; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool. Install it first (see docs/1-setup.md), then run this again."; exit 1; }
done
# Before anything is downloaded: is there room for what is still missing? Measured here, on this computer.
# (About 8 GB in this folder for Mathlib's prebuilt files, about 3 GB for Lean and about 1 GB of downloaded
# archives under the home folder.)
free_gb() { df -Pk "$1" | awk 'NR==2 {print int($4 / 1048576)}'; }
volume() { df -Pk "$1" | awk 'NR==2 {print $1}'; }
elan_home="${ELAN_HOME:-$HOME/.elan}"
toolchain="$(tr -d ' \n\r' < lean-toolchain | sed 's|/|--|g; s|:|---|g')"
need_here=0; need_home=0
[ -d .lake/packages/mathlib/.lake/build/lib ] || { need_here=8; need_home=1; }
[ -d "$elan_home/toolchains/$toolchain" ] || need_home=$((need_home + 3))
short=""
if [ "$(volume .)" = "$(volume "$HOME")" ]; then
  [ "$(free_gb .)" -ge $((need_here + need_home)) ] || short="about $((need_here + need_home)) GB are needed on the disk that holds this folder, and $(free_gb .) GB are free"
else
  [ "$(free_gb .)" -ge "$need_here" ] || short="about $need_here GB are needed on the disk that holds this folder, and $(free_gb .) GB are free"
  [ "$(free_gb "$HOME")" -ge "$need_home" ] || short="${short:+$short; }about $need_home GB are needed on the disk that holds the home folder, and $(free_gb "$HOME") GB are free"
fi
if [ -n "$short" ]; then
  echo "Not enough free disk to set up: $short. Nothing was downloaded. Tell the user; do not delete anything to make room. Run this again when there is room."
  exit 1
fi
if ! command -v lake >/dev/null && [ ! -x "$elan_home/bin/lake" ]; then
  echo "Installing elan, Lean's toolchain manager: downloading and running Lean's official installer from elan.lean-lang.org…"
  curl https://elan.lean-lang.org/elan-init.sh -sSf | sh -s -- -y --default-toolchain none
fi
export PATH="$elan_home/bin:$PATH"
# Memory decides how much may be compiled side by side (docs/6-pacing.md, "Memory"). Measured before the first
# build, which on a small computer must already run one file at a time.
gb=$(python3 -c 'import sys; sys.path.insert(0, "tools"); import check; g = check.memory_gb(); print(int(g) if g else "?")' 2>/dev/null || echo "?")
if [ "$gb" = "?" ]; then
  memory="The memory of this computer could not be measured: if it has less than 12 GB, compile one file at a time (docs/6-pacing.md, \"Memory\"): no sub-agents compiling side by side, and LEAN_NUM_THREADS=1 in front of every lake build."
elif [ "$gb" -lt 12 ]; then
  memory="This computer has about $gb GB of memory: compile one file at a time (docs/6-pacing.md, \"Memory\"): no sub-agents compiling side by side, and LEAN_NUM_THREADS=1 in front of every lake build."
  export LEAN_NUM_THREADS="${LEAN_NUM_THREADS:-1}"
else
  memory="This computer has about $gb GB of memory."
fi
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
echo "$memory"
echo "Set-up complete."
