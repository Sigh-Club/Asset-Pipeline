# The 2009 DoW2 bar — one real gate

One command, one verdict. `tools/bar_gate.py` is the acceptance bar for an IoA unit
GLB. Every number is either measured from the real Dawn of War II Retribution unit
corpus or a functional check on the candidate. There is no hand-chosen policy pass.

```sh
bash tools/build_bar_unit.sh            # generate + gate (must PASS)
python3 tools/bar_gate.py <unit.glb> --profile infantry --three
python3 tools/bar_gate.py --validate-corpus <lab-corpus-dir>   # bar must pass 46/46 real units
python3 tools/bar_gate.py --calibrate <lab-corpus-dir>          # regenerate the bar config
```

The bar lives in `configs/bar/dow2_bar.json` (domain `../Imperium-of-Ash/frontend/public/assets/
models/units/lab`, 46 converted DoW2 units). `--validate-corpus` must return 46/46 PASS; if a
real DoW2 unit fails, the gate is wrong, not the corpus.

## What it measures

| Group | Check | How it is decided |
|---|---|---|
| Budget | tris, prims, materials, joints, clips, bytes, texture px | corpus p10/median/p90/max; fail above corpus max, warn above p90 |
| Structure | glTF skin/rig integrity, ≤4 influences, normalised weights, valid indices, IBM | `glb_contract.validate_primitives` (fail-closed) |
| Deformation | real skinning of the uploaded clips: tear, area change, triangle inversion, floor | sampled on the actual skin; fail above corpus max, warn above p90 |
| Animation | action families (idle/walk/run/aim/fire/reload/melee/death/hit/cover), non-static clips, loop seams | name families + per-channel motion amplitude |
| Surface | UV present + finite, texture map on a material, texture ≥ 256px | measured from the GLB |
| Usability | loads in the game's Three.js, drives every skinned mesh, plays every clip finite and grounded | `tools/bar_three.mjs` |

## The bar, measured 2026-12-29 from 46 real DoW2 units

| metric | p10 | median | p90 | max |
|---|---:|---:|---:|---:|
| triangles | 2,298 | 4,012 | 7,188 | 11,147 |
| primitives | 2 | 4 | 5 | 6 |
| materials | 2 | 4 | 5 | 6 |
| joints | 18 | 52 | 74 | 110 |
| clips | 5 | 12 | 21 | 31 |
| images | 5 | 12 | 16 | 19 |
| texture px | 512 | 1024 | 1536 | 2048 |
| tear (>1.5× edges) | 0 | 0.017 | 0.071 | 0.420 |
| area change (>50%) | 0.001 | 0.055 | 0.154 | 0.751 |
| inverted triangles | 0 | 0.008 | 0.033 | 0.107 |

## First build that passes

`tools/blender/bar_unit_build.py`: clean 53-joint MPFB base rig (`base02/native_oracle.glb`,
26,756 tris) + helmet/chest/shoulder plates, decimated to 6,777 tris, 2 materials
(`cloth_underlayer`, `armor_cinderborn_warped_plate`, 512 px), 31 authored clips from the
`author_clips.py` pose library remapped to the 53-joint bone names.

`output/bar-unit/bar_unit.glb`: PASS — 6,777 tris, 53 joints, 31 clips, 2 materials,
tear 0.006 / area 0.019 / inverted 0.0007, min Y −0.037, Three.js loads and plays 31/31.

The 2026-12-30 visual review rejected that baseline. Current candidate `output/bar-review-04/bar_unit.glb` passed twice with 7,172 triangles, 53 joints, 31 actions, 6 primitives and 3 materials. See `reports/concepts/review-20261230/REVIEW.md`. Use a fresh output directory.

## What this gate is not

- It does not certify visual art quality or concept likeness — that stays owner review (P2).
- `tools/glb_contract.py` remains a structural file check; its old `LIMITS`/`REQUIRED_CLIPS`
  policy is not the acceptance bar. Do not re-introduce a hand-chosen triangle ceiling or a
  31-name clip list as "the 2009 floor".
- A kinematic range sampler is not continuous collision proof; the gate bounds tear, floor
  and playback, not every wall contact.

## Known real defects the gate found

- `Imperium-of-Ash/.../units/ioa_line_11.glb` (the game's served line unit) has two flat
  placeholder clips: `aim_raise`, `aim_lower` (amplitude 0.0000). Recorded in KNOWN-ISSUES.
