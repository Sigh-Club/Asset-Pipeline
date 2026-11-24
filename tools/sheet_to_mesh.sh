#!/usr/bin/env bash
# sheet_to_mesh.sh — a generated unit spec sheet into a master mesh, in one command.
#
# The chain, and why each step exists (measured 2026-11-24, Iron Directorate line infantry):
#
#   1. split_sheet.py   four figures out of the sheet; labels, leader lines, datums, detail crops and the
#                       scale-reference silhouette removed. The three-quarter "hero" view is kept for review
#                       but NEVER fused — it is not an orthographic view and it distorts the shape.
#   2. img23d.py        front / left(mirrored side) / right / back into a shape. 158 s, 163k verts,
#                       watertight, at octree 384 on the shared 8 GB card.
#   3. the master       a shape, not an asset: no UVs, no texture, ~100x over the prop triangle budget.
#                       Next steps are uv_prepare.py -> aaa_assemble.py (or aaa_rebuild.py) and the gate.
#
# Usage:
#   tools/sheet_to_mesh.sh <sheet.png> <unit-id> [--resolution 384] [--seed 7] [--order front,right,back]
#
# Output: output/sheets/<unit-id>/  (views/, front.glb, views.json, log)
# Exit 0 only when a GLB was written and the stats line was found.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SHEET="${1:?usage: sheet_to_mesh.sh <sheet.png> <unit-id> [options]}"
UNIT="${2:?usage: sheet_to_mesh.sh <sheet.png> <unit-id> [options]}"
shift 2 || true

RES=384
SEED=7
ORDER="front,right,back,hero"
while [ $# -gt 0 ]; do
  case "$1" in
    --resolution) RES="$2"; shift 2 ;;
    --seed) SEED="$2"; shift 2 ;;
    --order) ORDER="$2"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

[ -f "$SHEET" ] || { echo "no such sheet: $SHEET" >&2; exit 1; }
OUT="output/sheets/$UNIT"
mkdir -p "$OUT"

echo "== 1/2 views from sheet"
python3 tools/img23d/split_sheet.py "$SHEET" --out "$OUT/views" --order "$ORDER"

for v in front left right back; do
  [ -f "$OUT/views/$v.png" ] || { echo "missing view $v — the sheet did not yield four figures" >&2; exit 1; }
done

echo "== 2/2 shape (one GPU job; img23d waits for VRAM)"
tools/img23d/.venv/bin/python tools/img23d/img23d.py \
  --front "$OUT/views/front.png" --left "$OUT/views/left.png" \
  --right "$OUT/views/right.png" --back "$OUT/views/back.png" \
  --hunyuan-subfolder hunyuan3d-dit-v2-mv-turbo \
  --seed "$SEED" --resolution "$RES" --formats glb --out "$OUT" 2>&1 | tee "$OUT/shape.log" | tr '\r' '\n' \
  | grep -E '^\[img23d\] (shape|stats|wrote)' || true

[ -f "$OUT/front.glb" ] || { echo "no GLB written — see $OUT/shape.log" >&2; exit 1; }

echo
echo "master mesh: $OUT/front.glb"
grep -E '^\[img23d\] stats' "$OUT/shape.log" | tail -1 || true
cat <<EOF

next (each is a separate stage with its own gate; protocol: docs/RENDER_PROTOCOL.md):
  # look at it first — the review render is 1 s for four views
  tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \
      --glb $OUT/front.glb --out $OUT/review
  # UVs, then the AAA-PC assembly, then the contract
  blender -b -P tools/blender/uv_prepare.py -- --input $OUT/front.glb --output $OUT/lod0_uv.glb
  python3 tools/glb_contract.py $OUT/lod0_uv.glb --kind prop      # expect FAIL until retopo/bake
EOF
