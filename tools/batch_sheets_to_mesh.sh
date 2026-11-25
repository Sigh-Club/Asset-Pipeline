#!/usr/bin/env bash
# batch_sheets_to_mesh.sh — every generated unit sheet we own, through the mesh chain, unattended.
#
# No image generation is needed for this. It walks a TSV of "<sheet>\t<unit-id>" (built by the caller),
# runs tools/sheet_to_mesh.sh for each, then the review render, and logs per unit. A failure on one unit
# never stops the batch — the log says which units produced a master and which did not, and that list is
# the deliverable.
#
# Usage: tools/batch_sheets_to_mesh.sh /tmp/sheet_batch.tsv [logfile]
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LIST="${1:?usage: batch_sheets_to_mesh.sh <list.tsv> [log]}"
LOG="${2:-output/sheets/batch.log}"
mkdir -p output/sheets
: > "$LOG"
ok=0; fail=0; n=0
while IFS=$'\t' read -r sheet unit; do
  [ -z "$sheet" ] && continue
  n=$((n+1))
  echo "=== [$n] $unit  <- $(basename "$sheet")" | tee -a "$LOG"
  if tools/sheet_to_mesh.sh "$sheet" "$unit" >>"$LOG" 2>&1; then
    if [ -f "output/sheets/$unit/front.glb" ]; then
      tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \
        --glb "output/sheets/$unit/front.glb" --out "output/sheets/$unit/review" >>"$LOG" 2>&1 \
        && { echo "OK   $unit" | tee -a "$LOG"; ok=$((ok+1)); } \
        || { echo "MESH-BUT-NO-RENDER $unit" | tee -a "$LOG"; fail=$((fail+1)); }
    else
      echo "NO-GLB $unit" | tee -a "$LOG"; fail=$((fail+1))
    fi
  else
    echo "FAIL $unit" | tee -a "$LOG"; fail=$((fail+1))
  fi
done < "$LIST"
echo "=== batch done: $ok ok, $fail failed, $n total" | tee -a "$LOG"
