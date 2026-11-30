# Trap ledger — symptom → cause → gate

Every row is a failure that cost a session, a build or a render. The ledger is ordered by **what
you see**, not by when it happened, so it can be queried while holding the failure in front of you:

```sh
rg -i "knees collapse|still boxes|see-through" docs/TRAPS.md
```

**Gate classes** (counted by `python3 tools/trap_audit.py`):

- `GATED` — a script fails the build or the contract when this recurs.
- `PARTIAL` — a script measures and reports it, but nothing blocks on the result.
- `UNGATED` — nothing looks. These are the rows that recur.

**Rules for adding a row**

1. Symptom first, in the words you would use looking at the failure. Not the cause.
2. The cause is the measured one, with the number that proved it. "Unwelded" is not a cause;
   "23,806 vertices for 5,210 real" is.
3. Name the gate, or write `UNGATED` and leave it visible. Do not invent a gate.
4. Long form stays in `docs/KNOWN-ISSUES.md` (agent-facing, gitignored) and
   `docs/DEVELOPMENT.md`. This file is the index, not the record.
5. A row that names a script must keep naming a script that exists — `trap_audit.py --strict`
   fails otherwise.

## Rig and skinning

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Every animation folds the mesh; limbs and fingers collapse onto one point | skin index→bone map solved by proximity, wrong on 29 of 35 indices against the model's own table | read the model's `FOLDSKEL` table, use the authored weight column | GATED — `tools/rig_fidelity.py`, `tools/dow2/chunky_mesh.py` |
| Unit renders as a pile of shards while the numeric gate says PASS | the gate measures deformation from *our* bind, so a wrong bind deforms "consistently" | render bind pose and an action frame; a build that has not been looked at is not certified | PARTIAL — `tools/render_lab.py` |
| Knees collapse at a deep squat; shoulder collapses at a 75° raise | stress poses were rig-local Eulers, and skin hidden under armour was being graded | world-space rotations through the joint; exclude armour-covered vertices; measure the clip envelope | GATED — `tools/rig_fidelity.py`, `tools/blender/clip_envelope.py` |
| MPFB's authored skin scores 0/6 where a heat solve scores 5/6 | bone pivots sat 17–62 cm from the corresponding MPFB joints | align each bone head onto the MPFB joint, keep direction and roll | GATED — `tools/blender/rig_alignment_check.py` |
| Absolute deformation thresholds reject the shipped reference (19.7× stretch, 120 inverted tris) | the thresholds were taste, not calibration | p99 stretch and collapsed edges calibrated against the shipped reference, 1.2× tolerance | GATED — `tools/rig_fidelity.py` (`reference_*`) |
| Armour plates come out as disconnected fragments | imported body unwelded — 23,806 vertices for 5,210 real | weld before region selection | PARTIAL — `tools/blender/make_plates.py` (welds, asserts bounding boxes), `tools/glb_contract.py` (warns above 2.9 verts/tri; the imported corpus itself sits at 2.92 median, which is why both stages kept hitting this) |
| Kit reads as slabs; "why is it still boxes" | primary volume was stacked bevelled cubes — a superellipse exponent of infinity | station-table loft, exponent 2.2–3.0 | GATED — `tools/blender/part_quality.py` (silhouette solidity) |
| Thigh plate builds 327 mm wide against a 170 mm target | per-part offsets were designed for boxes | re-place parts for the new mass distribution | UNGATED |
| Torso and limbs fuse into one shell | auto-weights across a fused mesh with no bone groups | hard-fail when no weight groups are produced; clean geometry first | PARTIAL — `tools/blender/make_body_mpfb.py` (reports weighted/orphan vertices) |

## Bake and texture

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Atlas is a scatter of specks; each face samples a random dot | unwelded low-poly — 30,376 vertices for 5,082 real, so every triangle is its own UV island | weld before unwrap and bake | PARTIAL — `tools/blender/bake_colour_only.py` (welds, prints before/after), `tools/glb_contract.py` (warns above 2.9 verts/tri; the imported corpus itself sits at 2.92 median, which is why both stages kept hitting this) |
| Bake captures flat grey instead of the concept texture | the high-poly's atlas is not linked to Base Color | drive the image through Emission and bake EMIT | UNGATED |
| Black holes in the bake | a 10k decimation of an 832k sculpt deviates further than the default cage | cage 0.12, max ray distance 0.30 | UNGATED |
| UVs off-lattice whenever packing translated an island | the snap step ran before `pack_islands` | re-lattice after the last operation that can move islands | PARTIAL — `tools/blender/palette_uv.py` (reports `islands_relattices`) |
| Insignia card is cut off; pale logo erased on a white card | fixed card crop; luminance keying | regenerate with margin; key on chroma | UNGATED |
| Emissive mask empty on every direction | no material carries an emissive slot | author an emissive trim zone | PARTIAL — `tools/style/check_master.py` (warning) |

## Import and decode

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Vehicle plays tipped onto its side | clip tracks applied index-to-index instead of through the clip's `hkAnimationBinding`; 33 clips across 8 units affected | map tracks through the binding, leave untracked bones at the reference pose | PARTIAL — `tools/dow2/action_motion.py` (per-bone travel) |
| Units see through, parts vanish at an angle | every material exported `alphaMode: BLEND` because glTF has no HASHED mode | export OPAQUE unless `dow2_alphaTest` is set; backface culling on | UNGATED |
| Head drawn twice, wreck head over the healthy one | every damage state and LoD imported | prune to `healthy` and the lowest LoD the part ships | UNGATED |
| Necron clips unreadable | zlib-compressed packfiles (`78 da`), skeleton with no name block | inflate, decode through the type table | GATED — `tools/dow2/chunky_mesh.py` (import fails) |
| Aim and fire read as static | the sampler compared frame 0 against 75% and missed the motion | measure peak over every frame | GATED — `tools/dow2/action_motion.py` |
| Farseer robe thrown off the body | its own clip rig is 72 bones against a 79-bone model table with cloth bones that no clip drives | drive it from the banshee's clips | UNGATED |
| Turret missing from the Chimera | part resolver dropped anything outside `armour/`, `weapons_*/`, `heads/`, `accessories/` | keep vehicle wargear as distinct attachment parts | UNGATED |
| Warboss is armour plates with no body | the wargear lists only armour overlays | add the body part explicitly | UNGATED |

## Contract and budget

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| A real unit is rejected for being too small | the 4,000-tri floor is a pixel-tier budget, not a form budget | per-kind floors; source meshes at 791 tris are legal | GATED — `tools/glb_contract.py` |
| A third of the roster "breaks" the 54-bone limit | 54 is DoW2's D3D9 constant budget, not a format fact | 256 for our engine; 54 printed as information | GATED — `tools/spec/validate_assets.py` |
| Palette tier and the engine contract disagree on the tri floor | `palette_3d` 1,200 ceiling vs 4,000 floor | profile raised to 4,000, reason recorded | GATED — `tools/glb_contract.py` |
| A part exceeds its measured budget (armour ≤2,500, head ≤1,000, pack ≤300, weapon ≤500) | budgets recorded but not enforced | enforce per-slot | UNGATED |
| A derived part is still too close to its source | nothing measures distinctiveness | silhouette IoU < 0.75 against the source in the 8-direction masks | UNGATED |

## Pixel tier

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Master speckles into 19–64 alpha components | decimating a shell with 8 components and coincident faces | weld, delete loose/degenerate geometry before decimation | PARTIAL — `tools/blender/decimate_unit.py` |
| Texel density +7.5% off contract on the lasrifle | collapse decimation produced long thin triangles whose UV areas snap badly | retopo with even quad density; per-face spread instead of area-weighted mean | PARTIAL — `tools/style/check_texel_grid.py` |
| Atlas utilisation 1.8–49% | smart projection and pack, not an artist pack | artist pack | UNGATED |

## Generation and access

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| TRELLIS 2 OOM on the 8 GB card | VRAM ceiling shared with the desktop | one GPU job at a time, profile gate | GATED — `tools/gpu_policy.py` |
| Longman renders 6× slower | EEVEE falls back to software EGL on CT 101 | Cycles CPU on Longman | UNGATED |
| `gemini-img` fails behind the web UI | transport and cookie handling | seed a real profile, drive it over CDP | UNGATED |
| The build dies before its first stage | the tool defaults are the other machine's: Blender at `/opt/blender-5.1.0-linux-x64/blender`, inputs under `/opt/ioa` | resolve Blender from `$BLENDER` then PATH; validate inputs before the first stage and name the missing path | GATED — `tools/build_unit.py` |
