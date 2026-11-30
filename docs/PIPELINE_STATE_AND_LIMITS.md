# Asset pipeline — state, limits, and why it keeps failing

> Written 2026-11-28 after a day of failed assembly attempts. This is the honest engineering
> record: what the pipeline is, how each stage actually works, every limit we have measured,
> and the structural reasons it does not converge. Read this before proposing a method change.
> Every number here was measured on this hardware; where a number is an estimate it says so.

---

## 1. The end goal, stated as a test

Not "we have a pipeline". A test that either passes or fails:

> Given a faction and a unit name, **one command** produces a GLB that:
> 1. contains the elements the concept sheet names, as separate parts (helm, cuirass,
>    pauldrons, backpack, belt, servo-ring, limbs, weapon);
> 2. is rigged to the 35-bone `bip01` skeleton and carries the 31-clip animation contract;
> 3. measures ≤ 4,000 tris soft / 25,000 hard, with UVs and a texture;
> 4. passes `tools/glb_contract.py --kind unit`;
> 5. **renders as the concept sheet** — a reviewer cannot tell the model from the sheet's
>    intent at thumbnail size;
> 6. runs unattended on Longman, with a human only approving the result.

**Status correction (2026-11-28, after review).** The first version of this document claimed
"we pass 1–4". That was wrong. At the time of writing, test 2 passed only on paper — the kit
and 64% of the body sat on `neutral_bone`, so nothing deformed — and test 3 failed (4,960
tris against a 4,000 soft budget). Only test 1 (parts present) genuinely held. The gate that
said "pass" was itself part of the problem: it checked that a skin *exists*, not that it works.

Current measured state, after the Phase 1 work in `docs/` and the new test suite
(`tools/blender/assembly_tests.py`): **10/10 assembly invariants hold** — height 1.818 m,
facing, symmetry, socket proximity, vertical order, no coincident centres, every part on its
intended bone, bone-follow under a 30° pose, 0% of body vertices on `neutral_bone`, and
weighted geometry on every leg bone. That is tests 1–4 genuinely passing for the first time.
Test 5 (reads as the sheet) still fails: the parts are boxes. Test 6 has no orchestrator.

---

## 2. What exists

| Component | Count / measure | State |
|---|---|---|
| Blender scripts in `tools/blender/` | **69** | working individually, no orchestrator |
| Design docs in `docs/` | **46** | detailed, partly contradictory |
| Part library | 11 parts, **796 tris**, 10/11 within budget | built, boxy |
| Assembled unit | **14 pieces, 4,960 tris** | assembled, does not read as the sheet |
| Base body | 1.82 m, A-pose, decimated to ~4,000 tris | rig binding broken (see §4.5) |
| Rig | 35 bones, 31 clips | works; body not properly weighted to it |
| Reference corpus measurement | median **3,687 tris**, 35 bones, 31 clips | done |
| Contract gate | `glb_contract.py` — 25,000 hard / 4,000 soft, skin+UV+texture+9 clips | implemented |

The reference corpus tells us the target is *small and simple*: median unit 3,687 tris,
armour is flat colour with **no texture**, a bolter is **162 tris**, per-slot medians are
armour 2,486 / head 948 / pack 308 / gun 190 / sword 264. We are not failing because the
target is hard. We are failing because our method cannot produce *form*.

---

## 3. How it actually works, stage by stage

### S1. Concept sheet — SDXL via ComfyUI

- Workstation RTX 3070 Ti 8 GB: SDXL 1024² 20 steps = **15.1 s** (0.75 s/step), measured.
- Longman (12 cores, 24 GB, no GPU): same job = **1,887 s = 31.5 min** (94.35 s/step),
  measured. Turbo 8 steps = 821 s. **CPU is 125× slower than the GPU.**
- Gemini sheets exist for 8 factions but 4 factions have **one sheet each**; there is no
  subscription any more.

**Limits.** SDXL gives a flat raster with no camera model: four views in one sheet are
*not* geometrically consistent, so they cannot be triangulated. There is no part list, no
silhouette mask, no depth, no scale bar unless the model happened to draw one. Text in the
sheet is frequently misspelled and sometimes meaningless.

### S2. Sheet → spec — human reading

`docs/UNIT_SPEC_LINE_INFANTRY.md` was produced by me reading the PNG and writing markdown:
element list, palette chips (`#304860`, `#486078`, `#D4AF37`), height 1.80 m.

**Limits.** This is the only "perception" step in the pipeline and it is a human/LLM reading
a picture. It is not repeatable, not measurable, and cannot be run per unit unattended. It
also produces prose, not numbers a fitter can use — the sheet says "segmented cuirass", not
"0.40 × 0.28 × 0.38 m at z = 0.46".

### S3. Concept → 3D — TRELLIS 2

Runs on 8 GB only with `TRELLIS_OFFLOAD_BLOCKS=1`, `chunk_size 8192`,
`--disable-cuda-malloc`, and unload/reset nodes between stages.

**Result measured: 290,000-vertex mesh; the "parts" are one fused shell (404,558 of 404,594
faces).** Arms fuse to the torso, cuirass fuses to the body. It is a *sculpt*, not a kit.

**Limit — this is the structural mistake.** Image-to-3D reconstruction produces a single
watertight surface. It cannot know that a pauldron is a separate object, so it welds it to
the shoulder. Every downstream problem (retopo, weighting, part placement) is a consequence
of trying to un-weld what the model deliberately welded.

### S4. Reconstruction → game mesh — retopo

`retopo_quad.py` (QuadriFlow) **refuses this mesh in Blender 5.1** — "needs to be manifold
and consistent normals" — even when both are verified true. The fallback is an adaptive
voxel remesh to a tri budget, which destroys edge flow; below ~8,000 tris the forms go
lumpy, and ~11,000 tris is where voxel holds shape.

**Limits.** No usable UVs from the source; texture has to be projected
(`project_concept_texture.py`), which is a camera-projection hack, not UV work. Decimation
to the 4,000 soft budget destroys anatomy.

### S5. Body — MPFB2 base mesh

`make_base_body.py`: MPFB2 (CC0), clears 9 shape keys, applies the "Hide helpers" MASK,
decimates 26,756 → 4,000 tris, envelope-binds to `bip01`.

**Measured defect — the binding is not real.** In the exported GLB, **7,144 vertices are
weighted to `neutral_bone`** (the catch-all). The per-bone clusters that do exist are
tiny: head 424, chest 138, pelvis 152, thigh 94/97, upperarm 56/49. Hands are the only
well-weighted limbs (792/745). **There is no `foot` or `shin` vertex group at all.**

Consequence: the body does not follow the skeleton; it is effectively a static mesh wearing
a rig. And no downstream stage can use bone data for fitting, because the bone data is
either wrong (see §4.4) or empty.

### S6. Parts — parametric boxes

`make_part_library.py` builds 11 parts from `bmesh` primitives: helm (faceted box + visor
slit + cheek plates + crest), cuirass (3 stacked plates), backpack, belt, servo-ring,
pauldron, boot, glove, knee, and a suppressed box-magazine autorifle.

**Limits.** They are boxes. Budgets are met trivially (796 tris total) because a box is
cheap — meeting a budget is not the same as having form. No bevels, no layered plate
overlap, no silhouette language, no UVs, flat colour only. At thumbnail size a box cuirass
reads as a box, not as armour.

### S7. Assembly — metric placement

`assemble_unit.py` rescales each part to real-world size at the body's height and places it
using vertex clusters where they exist and metric fractions where they do not. 14 pieces
(11 unique; boots, knees, gloves mirrored), 4,960 tris, exported with the rig's clips.

**This stage failed four times today before producing the current result**, and each failure
is a documented limit:

1. Bone-based placement put every part metres from the body — the glTF armature's bone heads
   are **not in the mesh's transform space**.
2. Vertex-cluster placement scaled parts to nonsense — the clusters are tiny (§4.5).
3. Offsets written as if the figure faced +Y put the backpack in front and the pauldrons
   inside the cuirass — **the figure faces −Y**.
4. An x anchor used the bbox edge instead of its centre, displacing the whole kit sideways.

All four were found by rendering and looking. None were caught by code.

### S8. Rig and skin

35-bone `bip01` with 31 clips exists and works (`rig_parts.py`, `rig_body.py`). Parts are
currently bound 100% to `neutral_bone`, so **the kit does not animate with the skeleton** —
the next defect to fix, and the reason the assembly is only half-alive.

Weapon attachment (`equip_weapon.py`) has never been verified in-engine; earlier attempts
placed the rifle at knee height because the hand centroid was computed in the wrong space.

### S9. Materials

Painted armour is dielectric (metallic 0, roughness 0.55–0.7), flat colour + AO, matching
the reference which ships **no normal, roughness or AO maps for armour**. This part is
correct and is the one stage that matches the source process.

### S10. Validation

`tools/glb_contract.py` checks tri counts, skin presence, UVs, texture and clip names.
It is a *structural* gate. It cannot tell whether the model looks like anything.

**There is no automated visual check anywhere in the pipeline.** The only quality gate is a
human (or me) looking at a render and saying "no".

### S11. Render and review

`render_ortho.py` (front/side/back), `render_8dir_v2.py`, `master_render.py`. Blender on
Longman: AO 512² 0.4 s, 2048² 4.1 s, Cycles 512² 4.4 s. EEVEE is 26.5 s (software GL) —
**Cycles only**.

---

## 4. The limit list

### 4.1 Generation
- 8 GB VRAM ceiling on the only GPU we own.
- CPU generation is 125× slower — not a workflow, an overnight job.
- No camera model in generated sheets → views cannot be triangulated.
- No part semantics, no masks, no depth, no scale.

### 4.2 Perception
- The sheet → spec step is human prose, not machine parameters.
- No measurement of the sheet's proportions; every number in the fit table was chosen by eye.
- Palette extraction is manual hex reading, not sampled.

### 4.3 Geometry generation
- Image-to-3D gives one fused shell; parts must be un-welded by hand.
- QuadriFlow refuses the mesh; voxel remesh is a stopgap with no edge flow.
- No UVs; textures must be projected.
- Decimation to budget destroys anatomy.

### 4.4 Rig transform space
- glTF armature bone positions are not in the mesh's space; any bone-driven placement is
  wrong by metres. This cost the first three assembly attempts.

### 4.5 Weighting
- 7,144 verts on `neutral_bone`; no foot/shin groups; limbs barely weighted.
- Consequence: body does not deform; parts bound to `neutral_bone` do not animate.

### 4.6 Part form
- Parts are boxes with flat faces; no bevel, no overlap, no chamfer, no plate layering.
- No silhouette design; the sheet's "faceted helm" and "segmented cuirass" are not modelled,
  they are approximated by a single box each.

### 4.7 Assembly
- Placement constants are hand-tuned per body; a new body invalidates all of them.
- No collision or interpenetration test.
- No automatic mirroring until it was added late.
- No verification that a part actually sits on the limb it claims.

### 4.8 Validation
- Structural only. No silhouette comparison, no coverage check, no "does it read" metric.
- Therefore the only loop is human review, which is why the same class of defect recurs.

### 4.9 Process
- 69 scripts, no orchestrator, no stage graph, no resumability.
- Every script carries its own assumptions about spaces, scales and naming, and they
  disagree with each other. That is the direct cause of today's four failures.

---

## 5. Root causes

**R1. We used AI reconstruction as the source of geometry.** It cannot be: reconstruction
produces one fused surface, and a game unit is a kit of separate parts on a shared skeleton.
Everything downstream is a fight against that decision.

**R2. The feedback loop is a human, not code.** Every correction today came from me looking
at a render. Nothing in the pipeline can say "that is wrong". Without a metric there is no
loop, and without a loop there is no convergence — only iteration by hand.

**R3. Constants were tuned by eye instead of derived by measurement.** The fit table is 11
rows of numbers I chose. That is why each new body breaks every placement.

**R4. Nothing measures "looks like the sheet".** We have a tri-count gate and a taste gate.
The thing we actually care about is unmeasured.

**R5. Sixty-nine scripts with no contract between them.** Each one re-derives scale, facing
and space for itself. Today's bugs were all *interface* bugs, not algorithm bugs.

---

## 6. What "AI-driven" would actually require

The word "AI" currently describes only S1. For the pipeline to be AI-controlled it needs
five things it does not have:

1. **A machine-readable unit spec** — JSON with parts, dimensions, positions, palette,
   bone attachment, and tri budget per part. Not prose. (`docs/asset_spec.json` exists but is
   not the authority the fitter reads.)
2. **Perception** — measure the sheet: silhouette, proportion ratios, palette by sampling,
   part bounding boxes. Output numbers, not sentences.
3. **A fitting loop with a computable objective** — place part, render, compare silhouette to
   the sheet, adjust. The objective has to be a number (silhouette IoU, part coverage,
   landmark error) so it can be optimised without a human.
4. **An orchestrator** — one command, stage graph, resumable, budgeted (which host, how long).
5. **A release gate that measures form**, not only structure.

---

## 7. Research agenda — the questions to answer

Ranked by how much they unblock.

1. **Procedural hard-surface generation instead of reconstruction.** How do Houdini/Geometry
   Nodes, or Blender's own parametric tooling, build a modular armour kit from parameters?
   If parts are *generated* to spec rather than reconstructed from an image, S3/S4 disappear.
   Look for: kitbash libraries, Houdini Digital Assets for armour, "modular armour generator".
2. **Automatic part fitting.** How do games fit armour to a body? Look for: skinning
   transfer, shrinkwrap/Data Transfer modifiers, blend-shape fitting, "garment fitting" in
   cloth research. This replaces the hand-tuned fit table.
3. **Silhouette-driven optimisation.** Fit geometry to a concept image by optimising a
   render against it. Look for: differentiable rendering (nvdiffrast, PyTorch3D,
   Mitsuba 3), silhouette IoU fitting, "image-guided shape optimisation". This is the missing
   feedback loop, and it can run on Longman because it is cheap at low resolution.
4. **Retopology that works.** QuadriFlow refused our mesh. Look for: Instant Meshes, QuadWild,
   Blender's Quad Remesher, voxel+shrinkwrap workflows, "field-aligned quad remeshing".
5. **Auto-rigging and verification.** How to verify a rig actually deforms? Look for:
   bone-follow tests, weight-island checks, Mixamo/AccuRIG/Rigify comparisons, "automatic
   rigging quality metric".
6. **Texture from concept without UVs.** Look for: triplanar projection, "texture projection
   from reference", decal systems, and whether flat colour + AO (which the reference uses)
   removes the problem entirely.
7. **Whether to keep image-to-3D at all.** The honest question: TRELLIS is excellent for
   organic sculpts and wrong for modular hard-surface kits. Look for what shipped games use
   for armour: modular kits, trim sheets, and decals — not reconstructions.

---

## 8. What to keep, what to drop

**Keep.** The reference-corpus measurements (they are the target). The rig and 31 clips. The
palette and flat-colour + AO material rule (it matches the source process). The contract gate.
The part library *idea* — a small reusable kit beats 49 bespoke units.

**Drop or demote.** Image-to-3D as the geometry source for units. Voxel remesh as the retopo
answer. Hand-tuned placement constants. Human review as the only quality gate.

**The one-sentence diagnosis.** We built a chain that reconstructs a *picture* into a *blob*
and then tries to make a *kit* out of it by hand; the fix is to generate the kit from
parameters and use the picture only to *measure* and to *judge*.
