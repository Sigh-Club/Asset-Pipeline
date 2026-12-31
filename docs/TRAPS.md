# Trap ledger — symptom → cause → gate

Every row is a failure that cost a session, a build or a render. The ledger is ordered by **what
you see**, not by when it happened, so it can be queried while holding the failure in front of you:

```sh
rg -i "knees collapse|still boxes|see-through" docs/TRAPS.md
```

**Gate classes** (counted by `python3 tools/trap_audit.py`):

- `GATED` — the named script/test rejects the documented case when invoked. This does not mean
  every legacy build driver invokes it, or that it establishes art approval.
- `PARTIAL` — a script measures and reports it, but nothing blocks on the result.
- `UNGATED` — nothing looks. These are the rows that recur.

**Rules for adding a row**

1. Symptom first, in the words you would use looking at the failure. Not the cause.
2. The cause is the measured one, with the number that proved it. "Unwelded" is not a cause;
   "23,806 vertices for 5,210 real" is.
3. Name the gate, or write `UNGATED` and leave it visible. Do not invent a gate.
4. Long form stays in `docs/governance/KNOWN-ISSUES.md` (agent-facing, gitignored) and
   the dated `docs/HISTORY.md` archive. This file is the index, not the record.
5. A row that names a script must keep naming a script that exists — `trap_audit.py --strict`
   fails otherwise.

## Rig and skinning

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Every animation folds the mesh; limbs and fingers collapse onto one point | skin index→bone map solved by proximity, wrong on 29 of 35 indices against the model's own table | read the model's `FOLDSKEL` table, use the authored weight column | GATED — `tools/rig_fidelity.py`, `tools/source_import/chunky_mesh.py` |
| Unit renders as a pile of shards while the numeric gate says PASS | the gate measures deformation from *our* bind, so a wrong bind deforms "consistently" | render bind pose and an action frame; a build that has not been looked at is not certified | PARTIAL — `tools/render_lab.py` |
| Knees collapse at a deep squat; shoulder collapses at a 75° raise | legacy stress poses used rig-local Eulers and graded armour-covered skin | validate rest/pivots and physical poses; review any hidden-skin/envelope exclusions rather than hiding a real fold | GATED — `tools/blender/deformation_tests.py`, `tools/blender/clip_envelope.py` (legacy conditional stress gate, not general motion approval) |
| MPFB's authored skin scores 0/6 where a heat solve scores 5/6 | bone pivots sat 17–62 cm from the corresponding MPFB joints | align each bone head onto the MPFB joint, keep direction and roll | GATED — `tools/blender/rig_alignment_check.py` |
| Absolute deformation thresholds reject the shipped reference (19.7× stretch, 120 inverted tris) | legacy stress thresholds lacked matched-reference calibration | historical stress harness compares p99 stretch/collapsed edges to a supplied baseline at 1.2× tolerance; review baseline and exclusions | GATED — `tools/blender/deformation_tests.py` (not the restricted sampler's candidate-derived `reference_*`) |
| Armour plates come out as disconnected fragments | historical topology-dependent region selection operated on split rendering vertices: 23,806 versus 5,210 positional groups | inspect intended connectivity; use a welded working copy only where needed, preserving seams/attributes/weights | PARTIAL — `tools/blender/make_plates.py` (legacy weld/box checks), `tools/glb_contract.py` (ratio warning is not a weld verdict) |
| Kit reads as slabs; "why is it still boxes" | stacked primitives and later generic lofts did not reproduce designed curvature/boundaries | author the selected concept's component cage; fit constrains clearance, not design | PARTIAL — `tools/blender/part_quality.py` measures silhouette solidity, not concept fidelity |
| Thigh plate builds 327 mm wide against a 170 mm target | per-part offsets were designed for boxes | re-place parts for the new mass distribution | UNGATED |
| Torso and limbs fuse into one shell | auto-weights across a fused mesh with no bone groups | hard-fail when no weight groups are produced; clean geometry first | PARTIAL — `tools/blender/make_body_mpfb.py` (reports weighted/orphan vertices) |

## Bake and texture

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Atlas is a scatter of specks; each face samples a random dot | historical unwrap treated split rendering triangles as separate islands: 30,376 vertices versus 5,082 positional groups | establish intended topology and UV islands on a working copy; preserve attribute/weight discontinuities and verify bake correspondence | PARTIAL — `tools/blender/bake_colour_only.py` (legacy weld reporting), `tools/glb_contract.py` (connectivity warning only) |
| Bake captures flat grey instead of the concept texture | the high-poly's atlas is not linked to Base Color | drive the image through Emission and bake EMIT | UNGATED |
| Black holes in the bake | historical 10k target deviated from its 832k source beyond the default cage | measure the actual corresponding surfaces, ray misses and wrong-part hits; historical 0.12/0.30 cage/ray trial is not a universal preset | UNGATED |
| UVs off-lattice whenever packing translated an island | the snap step ran before `pack_islands` | re-lattice after the last operation that can move islands | PARTIAL — `tools/blender/palette_uv.py` (reports `islands_relattices`) |
| Insignia card is cut off; pale logo erased on a white card | fixed card crop; luminance keying | regenerate with margin; key on chroma | UNGATED |
| Emissive mask empty on every direction | no material carries an emissive slot | author an emissive trim zone | PARTIAL — `tools/style/check_master.py` (warning) |

## Import and decode

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Vehicle plays tipped onto its side | clip tracks applied index-to-index instead of through the clip's `hkAnimationBinding`; 33 clips across 8 units affected | map tracks through the binding, leave untracked bones at the reference pose | PARTIAL — `tools/source_import/action_motion.py` (per-bone travel) |
| Units see through, parts vanish at an angle | every material exported `alphaMode: BLEND` because glTF has no HASHED mode | export OPAQUE unless `dow2_alphaTest` is set; backface culling on | UNGATED |
| Head drawn twice, wreck head over the healthy one | every damage state and LoD imported | prune to `healthy` and the lowest LoD the part ships | UNGATED |
| Necron clips unreadable | zlib-compressed packfiles (`78 da`), skeleton with no name block | inflate, decode through the type table | GATED — `tools/source_import/chunky_mesh.py` (import fails) |
| TRELLIS mesh looks complete in double-sided clay but vanishes or shades dark in Three.js | upstream o-voxel has no normal/sign channel and emits fixed-axis double-sided quads; 08 has 1,514,384 same-direction two-face edges, a synthetic closed cube 174 | treat raw output as double-sided; unify face orientations in a separate candidate (08 reduced to 29,143 without changing topology) | PARTIAL — `tools/img23d/trellis_mesh_audit.py` |
| Six million triangles yet thousands of holes and non-manifold edges | the raw decoder grid itself admits multiple crossing sheets; full-grid CPU/native parity is exact and `fill_holes` leaves 163,508 non-manifold edges | isolate the raw representation first; repair topology before decimation, texturing or rigging | PARTIAL — `tools/img23d/trellis_mesh_audit.py` |
| A repair mask meant to remove 82 faces leaves only 101 faces; reloaded Poisson mesh has scrambled bounds and repeated indices | installed cumesh `remove_faces` treats True as **keep** despite its docstring; pymeshlab matrices are non-contiguous and safetensors wrote raw layout | validate masks on a tetrahedron, use `np.ascontiguousarray` before saving, and enforce exact save roundtrip plus strict topology postcondition | GATED — `tools/img23d/trellis_repair.py` (postcondition/roundtrip exits 1) |
| Aim and fire read as static | the sampler compared frame 0 against 75% and missed the motion | measure peak over every frame | GATED — `tools/source_import/action_motion.py` |
| Farseer robe thrown off the body | historical import had 72 clip bones versus 79 model bones, including untracked cloth | verify that loadout's binding/reference and cloth handling; borrowing another unit's clips was an uncertified workaround, not compatible-rig proof | UNGATED |
| Turret missing from the Chimera | part resolver dropped anything outside `armour/`, `weapons_*/`, `heads/`, `accessories/` | keep vehicle wargear as distinct attachment parts | UNGATED |
| Warboss is armour plates with no body | the wargear lists only armour overlays | add the body part explicitly | UNGATED |

## Contract and budget

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| A real unit is rejected for being too small | the 4,000-tri floor is a pixel-tier budget, not a form budget | per-kind floors; source meshes at 791 tris are legal | GATED — `tools/glb_contract.py` |
| Valid imported rigs are rejected against the source's 54-bone budget | current scan counts 19 classified assets above 54, maximum 110 | retain project ceiling 256 and print 54 as source information; installed WebGL shader uses bone textures, not the old uniform-block explanation | GATED — `tools/spec/validate_assets.py` |
| Palette tier and the engine contract disagree on the tri floor | `palette_3d` 1,200 ceiling vs 4,000 floor | profile raised to 4,000, reason recorded | GATED — `tools/glb_contract.py` |
| A part exceeds the old sample-count target | observed sample counts were treated as universal slot maxima | declare a concept/camera-informed budget and check it; corpus medians are not hard limits | UNGATED |
| A derived asset is called original from an outline score alone | old proposed IoU threshold had no provenance or rights evidence | review actual input licences and the approved own-art design; no numeric outline score settles permission | UNGATED |

## Pixel tier

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Master speckles into 19–64 alpha components | decimating a shell with 8 components and coincident faces | weld, delete loose/degenerate geometry before decimation | PARTIAL — `tools/blender/decimate_unit.py` |
| Texel density +7.5% off contract on the lasrifle | collapse decimation produced long thin triangles whose UV areas snap badly | retopo with even quad density; per-face spread instead of area-weighted mean | PARTIAL — `tools/style/check_texel_grid.py` |
| Atlas utilisation 1.8–49% | smart projection and pack, not an artist pack | artist pack | UNGATED |

## Correction-phase controls — 2026-12-04

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Body stays frozen beneath moving plates while structure says PASS | whole-file OR flags let a weighted plate certify an unbound body; original checker passes the negative fixture | validate each primitive and actual mesh-node skin/rigid ownership | GATED — `tools/glb_contract.py`, `tools/test_asset_validation.py` |
| Rig reports zero penetration with no recognised limbs | historical lab sample counted zero limb triangles; empty corpus also returned success | require measured anatomy/nonempty corpus and report coverage; reject non-finite transforms and unsupported names/layouts | GATED — `tools/rig_fidelity.py`, `tools/test_asset_validation.py` |
| Moving body fails displacement because the sampled time is past the action | first constant root sampler reduced to 0/2.0833 s inferred 0.48 FPS instead of declared 24 | use verified source timing with --fps; never add root motion to fool rate inference | PARTIAL — `tools/rig_fidelity.py`, `tools/test_asset_validation.py` (explicit rate honoured; default inference remains approximate) |
| Extra blended mesh disappears from the deformation verdict | largest primitive only; dominant-joint agreement at bind misclassified blended weights as rigid | fail unmeasured deforming primitives; inspect actual single-joint weight data | GATED — `tools/rig_fidelity.py`, `tools/test_asset_validation.py` |
| Unsupported transformed/multi-skin/instanced assembly is measured using skin zero | evaluator assumed one identity-space mesh family | explicit domain preconditions and FAIL/unsupported, not guessed transform arithmetic | GATED — `tools/rig_fidelity.py`, `tools/test_asset_validation.py` |
| Valid flat-colour or held-pose data is rejected as a delivery-policy failure | portable checker inherited file-wide UV and two-key moving-clip assumptions | resolve actual sampled UVs and allow one-key held samplers; retain separate strict UV0/31-moving-clip policy and invalid-time negatives | GATED — `tools/spec/validate_assets.py`, `tools/test_material_sampling.py` |
| One malformed GLB aborts the entire portable scan | null mesh/node records raised an uncaught AttributeError outside the container parser | report a named per-file failure and continue to the valid sibling; fixture covers both record types and mixed batch | GATED — `tools/spec/validate_assets.py`, `tools/test_material_sampling.py` |
| Detailed slots or components escape explicit colouring | name fallback clears materials; nested images and Icosphere-prefixed components were overlooked | exact assignments for every exported mesh, colour space and pre-mutation guards; reject nested detail/shared-mesh conflicts | GATED — `tools/blender/component_materials.py`, `tools/test_component_materials.py`, `tools/blender/check_method_foundation.py` |
| Diagnostic views gain lights or clip wide/renamed components | 2/4/6 light accumulation; name-based widget exclusion; portrait width ignored | fixed 60/180 W rig, disable import bone widgets and fit actual mesh bounds to aspect; test projected corners | GATED — `tools/blender/check_method_foundation.py`, `tools/test_component_materials.py` |
| Positive metric inset expands a plate | CCW edge normal pointed outward | inward normals for both windings | GATED — `tools/blender/check_method_foundation.py` (metric square fixture only) |
| Pauldron boundary becomes an arbitrary crossing polygon | set of perimeter vertices treated as ordered loop | deterministic edge traversal; reject multiple/branched loops | GATED — `tools/blender/check_method_foundation.py` (boundary fixtures, not art approval) |
| Shell helper accesses deleted modifier RNA | bevel properties read after modifier apply removed the object | save reporting values before apply | GATED — `tools/blender/check_method_foundation.py` |
| Kit stub says success without building anything | comments/cd/echo returned zero | fail explicitly as NOT IMPLEMENTED without touching worker paths | GATED — `tools/blender/build_kit.sh`, `tools/test_legacy_entrypoints.py` |
| Reviewer brief silently omits an owner or rewrites code comments | missing-file continue and heading regex ignored fences | require every source before write; fence-aware nesting, fingerprints and stale check | GATED — `tools/test_frontier_brief.py`, `tools/build_frontier_brief.py` |
| Missing-image queue uses stale art labels or treats family sheets as missing units | old totals and art:exists are not file/approval inventory | exact card/filename inventory, explicit related families and TODO drift check | GATED — `tools/spec/concept_inventory.py`, `tools/test_concept_inventory.py` |

## Engine animation and cover

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| Kneeling soldier's feet crawl metres sideways when firing off-axis | engine overwrote the authored wall-normal pivot with `atan2(target)` on the root; right-side turn opposed the clip (2.542 m vs 0.324 m slower-ankle travel) | profiled GLBs keep the pivot on the root and apply residual yaw ≤ 45° to `spine_01` after mixing, restored before the next mix; out-of-arc records `cover-aim-reposition-required` | GATED — `tools/engine_cover_probe.mjs` (legacy stock-angle must fail), `frontend/src/three/__tests__/coverAim.test.ts` |
| Soldier spins and slides up to 25 cm on leaving low cover | the 175 mm hold inset is baked in `cover_low_*` but not in `cover_exit_*`; exit snapped root yaw 0.31→0 and the inset vanished in one fade | transfer the inset to the root by the exit clip's effective weight and hold the cover facing until the walk starts | GATED — `tools/engine_cover_probe.mjs`, `tools/render_engine_review.mjs --move`, `frontend/src/three/__tests__/coverAim.test.ts` |
| Kneeling pilot buries its pack in the real half-wall | 175 mm inset was authored against a 190 mm proxy; the shipped `cover-2` prop is 550 mm deep (475–608 vertices inside, 154.8 mm) | register the placed cover prop's world bounds; attach the pose to the actual near face | PARTIAL — `tools/render_engine_review.mjs` (sampled vertex containment, not continuous collision) |
| Walk clip's feet slide ~2.1 m/s against a 1.4 m/s translation | foot-extrema velocity double-counts swing and toe roll (measured 2.117 / 2.707 vs authored support velocity 1.939 / 2.969 m/s) | carry `ioaNominalGait` in GLB extras and prefer it in `measureLocomotion` | GATED — `frontend/src/three/__tests__/locomotion.test.ts` |

## Generation and access

| Symptom | Cause | Fix | Gate |
|---|---|---|---|
| TRELLIS 2 OOM on the 8 GB card | VRAM ceiling shared with the desktop | one GPU job at a time, profile gate | GATED — `tools/gpu_policy.py` |
| Longman renders 6× slower | EEVEE falls back to software EGL on CT 101 | Cycles CPU on Longman | UNGATED |
| `chatgpt-web` fails behind the web UI | transport and cookie handling | seed a real profile, drive it over CDP | UNGATED |
| The build dies before its first stage | the tool defaults are the other machine's: Blender at `/opt/blender-5.1.0-linux-x64/blender`, inputs under `/opt/ioa` | resolve Blender from `$BLENDER` then PATH; validate inputs before the first stage and name the missing path | GATED — `tools/build_unit.py` |
| Attaching a concept spec sheet returns a copy of the sheet, not a material swatch | the 2026 image model edits an attached image instead of following the text prompt (measured twice, 'do NOT copy the layout' prefix ignored) | material swatches use concept hex/callouts in the prompt text; `--attach-reference` only for sheet-derivative jobs | GATED — `tools/generate_library.py` (opt-in flag; archived in `assets/generated/_superseded/`) |
| `chatgpt-web --image` silently sends no image | the composer has four hidden `input[type=file]`; the first is the camera input and ignores files; CDP resolves relative paths against Chrome's cwd | select `aria-label="Attach files"` and resolve absolute paths; check `attached: [true]` | GATED — `tools/review/chatgpt_web.py attach_image()` |
| `blood` prompts return text only | the image model declines gore terms (`fx_blood_splatter`, `decal_blood_pool` failed 4× with blood/crimson wording) | reword to "dark red paint" with the same visual description | GATED — manifest status `failed` + text; retry `--missing` |
| A generated image saves as an undecodable `.webp` | the in-page `fetch`->FileReader download can return a truncated blob; PIL raises `UnidentifiedImageError` | validate the saved image, record the entry `failed` with the reason, retry the data-URL fetch once, re-run `--missing` | GATED — `tools/generate_library.py` (per-entry failure branch) + `tools/review/chatgpt_web.py` (one retry) |
