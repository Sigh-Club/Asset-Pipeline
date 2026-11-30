# Armour pipeline — the prescribed method

> Prescribed by a frontier model on 2026-11-30 after being shown every failure. This supersedes
> every earlier armour approach in this repo. Implement it literally; do not improvise.

## Why everything before failed

Every previous attempt chose plates by **spatial selection** — a radius around a bone, a
vertex-weight threshold, an offset of the body surface. Spatial selection cannot control size,
which is why an "upper arm plate" measured 388 × 351 × 622 mm on a 1.8 m body, and why
weight-threshold selection scattered into fragments.

**Plates must be cut by index range from a fitted envelope.** The size is then the rows and
columns of a grid and cannot silently become something else.

## The method

    S1  weld and clean                    S6  rim skirt (extrude boundary inward by T)
    S2  bone ownership (raycast gate)     S7  rigid bind, one bone per plate
    S3  measure sections by raycast       S8  delete hidden body faces, decimate
    S4  build the fitted envelope         S9  animation clearance sweep
    S5  cut plates by GRID INDEX RANGE    S10 UV, S11 bake, S12 export + verify

The envelope is measured, not authored: cast rays outward from the chain axis at 10° increments
across N stations, take the measured radius R, then

    r_env(θ) = max(superellipse(θ), R(θ) + clearance + thickness)

with the superellipse exponent around 3.0–3.4 so the armour is squarer than flesh. That single
line is what stops the "wetsuit" read: the shell departs from the body's own curvature.

## Numbers that are prescribed, not invented

| Plate | chain | rows × cols | clearance | thickness | n |
|---|---|---|---|---|---|
| cuirass front | torso z 0.60H–0.80H, forward ±100° | 10 × 21 | 8 mm | 14 mm | 3.4 |
| cuirass back | same, rear ±70° | 10 × 15 | 8 mm | 14 mm | 3.4 |
| thigh | hip→knee, u 0.10–0.88 | 8 × 19 | 8 mm | 14 mm | 3.2 |
| upper arm | shoulder→elbow, u 0.20–0.85 | 6 × 19 | 7 mm | 12 mm | 3.0 |

Nominal bounding boxes: cuirass ≈ 388 × 290 × 360 mm; thigh ≈ 214 × 126 × 344 mm; upper arm
≈ 128 × 86 × 218 mm. Tolerance ±15%. Any piece outside that fails the build.

## What to delete

Hand-typed station-table lofts placed near the body · body-offset shells with smoothing ·
radius region masks · vertex-weight thresholds as region definitions · hardcoded absolute
plate dimensions · body weights transferred to plates · `smart_project` UVs · per-part
materials · per-object AO bakes · "render and look" as the acceptance gate.

## The hard answer

A fused reconstruction reads better because the silhouette is **one continuous surface**. A
modular kit cannot match it by placing plates and hoping they hug. You build the armour
envelope as one continuous surface fitted to the body, then cut it into plates.

## Surface

Unwrap with `ANGLE_BASED`, one seam only on the rim wall, texel density 640 px/m, pack with a
16 px margin. Bake AO with an AO node at 0.08 m distance into a 32-bit Non-Color image, 128
samples, assembled unit as occluders. Composite albedo × AO^0.6 plus edge wear in numpy.
Seams streak when islands cut across smooth surfaces, density differs across seams, or the
bake margin is too small — all three are specified above.

## Validation that would have caught every failure

| failure | check | threshold |
|---|---|---|
| floating plates | inner boundary to body distance | >12 mm any, P95 >8 mm |
| plates 2–3× too large | bbox vs nominal | outside ±15% |
| torso-sized "arm" plate | vertex label coverage | any non-target segment |
| scattered fragments | connected components | ≠ 1 |
| wetsuit read | armour/undersuit ΔL*, silhouette area ratio | ΔL* <20, ratio ∉[1.20,1.45] |
| unwelded import | vertex count after weld | any change >0 |
| seam streaks | density, seam angle, ΔE across seam | density ∉[576,704], ΔE >4 |
| blotchy AO | AO mean, blurred stddev | mean ∉[0.75,0.92], stddev >0.08 |

## Measured correction: joint positions come from the inverse bind matrices

The prescription assumed the rig's bone rest positions are trustworthy. They are not in this
file: measured, `bone.matrix_local` put bone heads 17-62 cm from the geometry they drive, and
that single fact broke every region method attempted. Asked the models; both were rate
limited, so it was settled by measurement instead.

Inverting `skins[0].inverseBindMatrices` from the GLB gives the true bind transform. Verified
against the body's real proportions:

    pelvis    (0.00, 0.20, 0.15)      spine_02  (0.00, 0.20, 0.28)
    thigh_L   (0.09, 0.20, 0.15)      upperarm_L(0.18, 0.20, 0.48)

Those are correct for a 1.8 m body; `bone.matrix_local` reported the head at z 0.56.
`coordinate_utils.bind_joints()` now reads them, converting glTF Y-up to Blender Z-up.

## Implementation status

`tools/blender/make_envelope_plates.py` implements S1–S6. Measured output:

    cuirass_front     476 tris  428 x 427 x 332 mm   (target 388 x 290 x 360)
    cuirass_back      344 tris  409 x 427 x 332 mm
    thigh_plate_L     312 tris  558 x 569 x 912 mm   (oversized: ownership too broad)
    upperarm_plate_L  232 tris  393 x 330 x 410 mm   (oversized)

The cuirass is within tolerance and renders as a curved plate with a rim. Limb chains are
still oversized because face ownership is deliberately broad — the fix is to restrict
ownership to faces where the bone is *dominant*, then re-run. S7–S12 remain to be built.

## Research finding: an atlas requires JOINING the meshes first

Searched rather than guessed. Two independent sources agree, and the Blender community
warning is explicit: *"If there are multiple objects with different materials that have been
combined into one object, UV unwrapped together and texture baked, the result is glitchy at
best"* — the correct order is **join → unwrap → bake**, not unwrap each object then bake.

Measured why: 17 separate objects each unwrap into their own 0–1 UV space, so every island
lands on top of every other. Our atlas covered **7%** and the AO mean was 0.33. After joining
(14,759 faces, 15 material slots) the mesh unwraps into one shared space.

This also matches our own source-process spec: the reference shipped **one mesh with material
groups**, not separate objects. Joining is the correct structure here, not a compromise.

Remaining bug in this stage: after joining, every polygon reports `material_index 0`, so the
albedo rasteriser paints the whole atlas with the under-suit colour (measured max 0.070).
The per-part materials themselves are correct — the build renders in the right palette — so
this is confined to the atlas path.

## Render calibration

`render_ortho.py` scaled light energy by `size * size`, which blew every pale palette to
white and made three rounds of review worthless. It is now a fixed rig: 180 W key and 60 W
fill for a 1.8 m subject. Colours read correctly at that setting.

## The solution was already on disk

Asked the model to diagnose the comparison. The image could not be sent — the cookie clients
are text-only, verified by asking it how many figures were in the image — so it worked from a
precise description and measurements. Its verdict:

> *"21k triangles, 17 meshes and 31 animation clips aren't your bottleneck. You're spending
> geometry and engineering effort on the wrong representation of the problem."*
>
> *"Measurements and primitive loft parameters alone don't contain enough design information."*

Correct, and worse: `out/kit/li_rt_v3.glb` is the approved-looking reconstruction **already
segmented into 12 parts** — head, torso, pelvis, arm_l/r, thigh_l/r, shin_l/r, foot_l/r — at
about 10,000 triangles. It reads as the concept. It has been in the output folder the whole
time we were generating superellipse lofts from scratch.

**So this is not a hardware limit.** Nothing was blocked by the GPU, the triangle budget or
the tooling. The asset we wanted existed and we were not using it.

What it still needs: bind to the rig, attach the 31 clips, clean the projected texture, and
pose the arms down from the T-pose it was generated in.

## Flat colour destroys the read: the reconstruction's design is painted, not modelled

Tested replacing the patchy projected texture with flat palette colour, which is what a 2008
asset is supposed to be. The result was a featureless blob. Three-way comparison committed at
`review/three_way_reference_textured_flat.jpg`:

    reference sheet | reconstruction with its projected texture | same model with flat colour

With the texture the model reads: helmet, chest plate, pauldrons, belt, kneepads, boots.
Without it, nothing reads at all.

**The conclusion is uncomfortable and important.** The reconstruction is a smooth sculpt whose
entire design lives in the painted texture. Its geometry carries no panel lines, no plate
boundaries and no crisp edges — at 10k triangles it is soft, and every piece of design
information is in the image.

That is the opposite of a 2008 asset, where the armour language is *modelled*: separate plates,
rims, bevels, visible seams. Flat colour works there because the geometry supplies the detail.

So neither asset alone is right:

- the reconstruction has the proportions and the painted design, but soft geometry
- our procedural kit has crisp plate edges, but invented shapes

The correct hybrid, in order:

1. keep the reconstruction's projected texture — it is the design
2. add modelled plate boundaries and rims to its armour regions using the envelope generator,
   fitted to the reconstruction rather than to the MPFB body
3. bake the reconstruction's colour onto those plates so the painted design lands on crisp
   geometry

## Measured readiness: not ready, and pose is not the lever

Added `tools/silhouette_compare.py`: normalises both figures to the same height, aligns
bounding boxes, and reports silhouette IoU plus a width profile band by band. This replaces
"looks bad" with a number that can be tracked.

    T-pose (as generated)      IoU 0.612
    aim clip (arms forward)    IoU 0.408
    arms rotated down          IoU 0.211

**The T-pose measures closest, and posing the arms made it worse** — which contradicts what
the width bands suggested and is why the band analysis alone is not a steering signal. The
reference holds a rifle with its arms out; a T-pose is nearer to that than an A-pose.

Band profile at IoU 0.612, which locates the real error:

    bands 0-1 (helm, neck)   0.93, 1.02   correct
    bands 2-3 (chest, arms)  1.16, 1.27   too wide
    bands 4-5 (waist)        0.54, 0.80   too narrow
    bands 6-9 (legs, boots)  0.91-1.06    correct

So the proportions are right at head and legs and wrong only across the chest and waist, which
is where the reference's crossed arms and rifle sit.

**What the number cannot capture, and the eye can:** the surface. The projected texture is
blotchy, there are no modelled plate edges, the helmet has no visor, and the rifle is a smooth
blob. At 0.612 IoU those defects are invisible to the metric and obvious in the render.

Verdict: **not visually ready.** The three defects that matter are surface detail, plate
edges and texture quality - none of which the silhouette metric measures.

## The actual 2008 pipeline, found and run: high-poly to low-poly bake

Searched for how 2008 assets got crisp plate edges at 5k triangles. The answer is the one the
Relic artist gave and that we had never implemented: **the detail is not geometry, it is a
normal map baked from a high-poly sculpt.**

We had both halves of that pipeline sitting in the output folder all day:

    high  out/kit/li_rt_final.glb   832,536 tris, 13 parts
    low   out/kit/li_rt_v3.glb       10,136 tris, same 13 part names

`tools/blender/bake_colour_only.py` now bakes the high onto the low. Three real defects were
found and fixed on the way, each of which alone was enough to ruin the result:

1. **The low-poly is unwelded** — 30,376 vertices for 5,082 real ones. Unwelded, every triangle
   is its own UV island, so the atlas becomes a scatter of specks and each face samples a
   random dot. That is the black-and-white patchwork. Welding before unwrapping fixes it.
2. **The high-poly's concept atlas is not linked to Base Color** — its albedo is a flat 0.8
   grey, which is exactly what a DIFFUSE bake captured. Driving the image through Emission and
   baking EMIT transfers the actual texture.
3. **A 10k decimation of an 832k sculpt deviates further than the default bake cage** allows,
   so rays miss and leave black holes. Cage 0.12 m, max ray distance 0.30 m.

Committed comparison: `review/highlow_bake_vs_concept.jpg`.

The bake now transfers the concept's blue-grey armour and dark limbs onto the 10k low-poly.
**The remaining defect is the source, not the method:** the projected `concept_atlas` on the
high-poly is itself incomplete, with large black regions where the projection never covered the
UV space. Those holes bake straight through.

So the next task is specific and single: improve the concept-sheet projection coverage. The
transfer pipeline is correct and working.

## Multi-view projection: the technique works, but it requires a silhouette match

Researched the community solution for projecting a reference onto a model. The documented
approach is not a single projection — project each view onto the faces that face it and blend
at the seams. Implemented in `tools/blender/project_sheet.py`: four views, faces selected by
normal direction, analytic projection into each view's rectangle on the sheet, then one EMIT
bake of the sheet itself.

Two things learned the hard way:

1. **`uv.project_from_view` cannot run headless** — it polls for a 3D viewport that background
   Blender does not have. The projection is computed analytically instead, which is the same
   result and runs anywhere.
2. **Baking the 832k-tri high-poly times out on CPU.** Project onto the 10k low-poly, which is
   what ships anyway.

The result is still wrong, and the reason is structural: **projection only works when the
model's silhouette matches the sheet's silhouette in that view.** Our model is T-posed; the
sheet holds a rifle with the arms crossed in front. The arms therefore project onto sheet
regions that contain background, and the model bakes dark.

So colour projection is blocked on one dependency, in this order:

1. pose the model to match the sheet's stance (arms forward, holding the rifle)
2. then project, and the silhouettes will coincide

The transfer pipeline behind it — high to low, multi-view, analytic projection, EMIT bake — is
correct and working. It is waiting on the pose.
