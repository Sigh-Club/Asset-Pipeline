# Unit build spec — Iron Directorate line infantry (extracted from the sheet)

> Read 2026-11-28 from `~/Downloads/gemini/HQ IOA/iron_directorate/iron_directorate__line_infantry__02.png`
> ("INDUSTRIAL DESIGN SPECIFICATION SHEET", 2730×1536, spec ref ID-LI-884-REV.D).
> This is the build order for the model. Each line is a **separate element**, not a detail
> on a blob.

## Sheet facts

| | |
|---|---|
| Unit | Line infantry (core unit), designation TYPE-04 "IRONFOOT" |
| Height | **1.80 m** (dimension line on the sheet) |
| Views supplied | front, left profile, back, right profile — **all in a posed stance holding the rifle** |
| Detail crops | helmet & visor detail; chest stencil & inspection stamp |
| Palette chips | **Forge Blue `#304860`**, **Deep Blue `#486078`**, **Acid Gold `#D4AF37`** |

## The elements, as the sheet names them

Each of these is a part we build and place. The sheet's callouts are the parts list.

**Head**
- faceted full-face helm
- warm-white visor slit
- flat faceted cheek plate (no crest, no snout)

**Torso**
- segmented cuirass, matte armour with machined panel seams
- chest stencil `ID-04 / LINE`, off-centre hazard stencil, inspection stamp
- exposed waist servo-ring
- belt plate with inspection stamp
- box ammunition backpack

**Limbs**
- block pauldron with chevron-cog stamp; serial on pauldron rim `SN-1804-9270-LI`
- armoured sleeves, elbow and knee plates
- gloves, boots

**Weapon — the sheet is explicit**
- braced two-handed **suppression autorifle**
- **integrated suppressor tube** (not a muzzle brake)
- **box magazine**, issue date `284.11`
- optic on a rail, slotted M-LOK-style handguard, pistol grip, stock

> Correction to what we built: our first weapon was a **drum-magazine** rifle. The sheet
> specifies a **box-mag suppressed autorifle**. The drum is wrong for this unit.

## What this means for the model

1. **It is an assembly, not a mesh.** The sheet lists ~15 discrete elements. Each is
   modelled, budgeted and placed separately — the same structure as the shipped corpus
   (`FOLDMESH` + `FOLDMGRP`, weapons as their own mesh, gear on bone markers).
2. **1.80 m, not 1.85 m.** The sheet gives the height; use it.
3. **Three colours only.** Forge Blue body, Deep Blue recesses, Acid Gold accents. No
   invented palette — these chips are the material spec.
4. **Detail level is "reads at 64 px", not 4K.** Panel seams, stencils and the visor slit
   are what carry the read; micro-detail is wasted.
5. **The pose on the sheet is not the bind pose.** The figures are braced holding the
   rifle. For rigging we need an A-pose body — either generated as an extra view or
   built, with the rifle attached at `hand_R` afterwards.

## Budget per element (reference corpus, measured)

| Element | Budget (tris) |
|---|---|
| helm | ≤ 950 (head slot median 948) |
| pauldron pair | ≤ 600 |
| cuirass + backpack | ≤ 1,600 |
| arms, legs, boots | ≤ 1,200 |
| belt, pouches, servo-ring | ≤ 300 |
| **autorifle** (suppressed, box mag) | **≤ 200** (gun median 190) |
| **unit total** | **≤ 4,500** (reference median 3,687) |
