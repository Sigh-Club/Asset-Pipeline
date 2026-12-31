#!/usr/bin/env bash
# build_bar_unit.sh — one command: generate a unit and gate it against the 2009 DoW2 bar.
#
#   bash tools/build_bar_unit.sh [output-dir]
#
# Blender build (clean base rig + armour + real multi-clip action library, all at the
# measured DoW2 budget) then tools/bar_gate.py --three (budget, skin, deformation,
# coverage, surface, Three.js playback). Exits non-zero unless the gate PASSES.
set -euo pipefail
OUT="${1:-output/bar-unit-$(date -u +%Y%m%dT%H%M%SZ)}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ -e "$OUT" ]]; then echo "Choose a fresh output directory. Preserving $OUT" >&2; exit 2; fi
blender -b --factory-startup -t 6 --python-exit-code 1 \
  -P tools/blender/bar_unit_build.py -- "$OUT"
python3 tools/bar_gate.py "$OUT/bar_unit.glb" --profile infantry --three
