# Plan to 2008 fidelity — what is missing, in order, with acceptance gates

> Written 2026-11-30 after asking the texture and hard-surface questions. It supersedes the
> ad-hoc task list: every work package below has a measured acceptance gate, because the
> lesson of this project is that an unmeasured "done" is how 31 empty clips shipped.

## 1. Where we are, measured

| Area | State | Verdict |
|---|---|---|
| Rig | joints aligned to MPFB at 0.00 cm residual; MPFB authored weights, 19,158/19,158 vertices | done |
| Animation | 31 clips authored, walk spread 1.98, zero static clips; deformation 5/5 in-envelope | adequate, unreviewed |
| Geometry | 4 of 11 parts rebuilt as station-table lofts (220/226/164/188 tris) | 60% |
| Part placement | lofted parts seat high; offsets tuned for boxes do not fit lofts | **broken** |
| Surface | every UV collapses to one palette swatch pixel; no AO, no panel lines, no wear, no team colour | **0%** |
| Validation | structural gate passes; form metrics exist but uncalibrated; no visual gate | partial |

## 2. The gap, stated plainly

A 2008 RTS unit is roughly half surface work: ~5,000 tris, a **1024² body/armour map, a
256×512 head map, and baked normal/cavity/AO** from a high-res sculpt. We have geometry at
~30% of budget and **no surface detail at all**. Geometry is the smaller remaining problem.

## 3. Work packages

### P1 — Part anchoring and the complete kit

**Why:** lofted parts carry their mass differently, so bbox-centre placement seats them wrong.
**Do:** define an attachment frame per part (contact face + authored offset), re-seat the four
lofted parts, then convert the remaining seven (belt, servo-ring, gloves, boots, knees, rifle)
to lofts.
**Gate:** every part's contact face within 20 mm of its socket; silhouette solidity 0.70–0.90;
contour points 12–30; zero interpenetration with the body beyond a declared clearance.

### P2 — UV atlas and texel density

**Why:** a single swatch pixel cannot carry AO, panel lines or wear.
**Do:** unwrap every part, normalise texel density to **~400 tx/m** (head 1.5–2×), pack with
`uv.pack_islands(rotate=False, scale=False, margin=8/1024, shape_method='AABB')`, seams on
hidden edges, no island overlaps.
**Gate:** texel density 400 ±15% per part, max/min across parts ≤1.25; UV fill ≥65%; zero
overlap; gutter ≥8 px; seam continuity ΔE ≤3.

### P3 — AO bake and albedo composite

**Why:** baked AO is most of what makes a 2008 asset read; it is also the cheapest.
**Do:** join duplicates of all parts in assembled pose as mutual occluders, bake AO at 2048²
(downsample to 1024² for antialiasing), Cycles CPU 128 samples, `world.light_settings.distance
= 0.15`, margin 8 `EXTEND`. Composite `albedo × remap(AO, 0→0.35, 1→1.0)` at strength 0.7.
**Gate:** AO mean 0.75–0.90, p5 ≥0.30, fraction below 0.7 between 8% and 25%.

### P4 — Painted panel lines and edge wear

**Why:** at 216 px a 2 mm geometric groove is invisible; a 3–4 texel painted line is not.
**Do:** paint panel lines 8–10 mm wide with ≥0.25 luminance contrast; edge highlights ~8 mm;
wear mask from **analytic rim/ridge distance in UV space** (not Cycles Pointiness, which is
garbage at 300 tris), thresholded and noise-broken.
**Gate:** edge density 3–12% of covered texels; diffuse luma p5 ≥0.10 and p95 ≤0.85; per-part
luma stddev ≥0.06.

### P5 — Team colour masks

**Why:** DoW2 shipped team colour; we have none.
**Do:** R = primary, G = secondary, B = trim, mutually exclusive (R+G+B ≤1). Bake an EMIT
material per material class into the atlas at 2048², downsample. Store the diffuse under mask
regions as desaturated luminance (0.6–0.8) so the tint does not muddy.
**Gate:** each channel covers 5–35% of texels; zero outside covered texels; rendering with two
team colours shifts hue ≥60° inside the mask and <5 ΔE outside.

### P6 — Normal map (deferred to Tier B)

**Why:** marginal at 216 px, near-zero at 88 px. AO plus painted edge highlights is the
correct first tier; per-pixel specular glints are the only thing AO cannot fake.
**Do:** Bevel-node bake at ~3 mm, or regenerate the loft at 8× station density with bevel and
displace, then bake selected-to-active with `cage_extrusion=0.02`.
**Gate:** normal z >0 on 100% of texels, mean vector length 1 ±0.02.
**Not before P3–P5 pass.**

### P7 — Animation quality pass

**Why:** the clips move but have never been reviewed frame by frame, and "moves" is not "reads
as a walk".
**Do:** foot planting, IK or corrected FK footfalls, weight shift, weapon-in-hand verified
across all 31 clips.
**Gate:** foot contact drift below 10 mm across walk/run cycles; weapon grip within 30 mm in
every clip; per-clip review against the reference clips.

### P8 — Reference comparison and visual gate

**Why:** we own an extracted DoW2-era marine (`site_bar.glb`) and have never put our unit
beside it at the same pixel height. That comparison settles more than any invented metric.
**Do:** same-framing sheets (concept, ours, reference) at 88 and 216 px; silhouette IoU against
the concept; calibrate `part_quality` thresholds against the reference asset's own scores.
**Gate:** silhouette IoU documented per view; form metrics within ±25% of the reference.

## 4. Shipping budget

| Tier | Maps | Compressed |
|---|---|---|
| A (minimum, ship this) | diffuse+AO 1024 DXT1, team mask 512 DXT1 | ~0.84 MB |
| B (once stable) | + normal 1024 BC5 + spec/gloss packed | ~3.3 MB |
| Full PBR | 4–5 maps | not 2008, overkill at 216 px |

## 5. Questions still open

1. **Part anchoring** — attachment frame, contact face, or mass centre, so a parametric part
   seats without per-part hand-tuning? (P1 depends on this.)
2. **Animation without an animator** — IK and foot planting, or corrected FK in the pose
   library? What separates "moves" from "reads as a walk" at this budget? (P7.)
3. **Form metric calibration** — absolute thresholds derived from `site_bar.glb`, or per-part
   silhouette comparison? (P8.)
4. **Normal map timing** — the answer says defer to Tier B; confirm that is right for a
   Dawn-of-War-II target rather than a later PBR-era one.

## 6. Order of work

P1 → P2 → P3 → P4 → P5 → (P8 calibration) → P7 → P6.

Surface (P2–P5) is the bulk of the remaining distance and is fully specified above. Form (P1)
is blocked only on the anchoring question, which is the next thing to ask.
