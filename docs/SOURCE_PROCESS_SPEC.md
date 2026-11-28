# The shipped 2009 process — reconstructed from Relic's own files

> Derived 2026-11-28 from the extracted DoW2 Retribution SGA at
> `Projects/Decompilor/work/dow2-retribution/sga/000_data/DATA/art/`
> (1,149 `.model`, 6,466 `.hkx`, 728 `.motiontree`, 1,409 `.marker`, 8,738 `.dds`).
> Every claim below names the artefact it came from. This is the specification our own
> construction should follow — not a style opinion.

## 1. Skeleton — standard 3ds Max Biped, named, with facial and armour bones

`strings .../race_chaos/troops/chaos_marine/chaos_marine.model` yields 49 `DATABONE`
records with these names:

```
skeleton_root, bip01, bip01 footsteps, bip01 pelvis
bip01 spine, spine1, spine2, spine3, bip01 neck, bip01 head
bip01 cheekbones, bip01 jaw, bip01 forehead
bip01 l/r clavicle, upperarm, forearm, hand
bip01 l/r thigh, calf, foot, toe0, kneepad
```

Lessons:
- The rig is a **stock Biped** (`bip01` prefix), not a bespoke skeleton. That is why
  every clip in the corpus retargets cleanly between units.
- It carries **facial bones** (`cheekbones`, `jaw`, `forehead`) — lip-sync/expression was
  in scope.
- It carries **armour bones** (`bip01 l kneepad`) — knee plates were animated separately,
  not weighted to the calf.
- 49 bones in the model vs 35 surviving in our GLB import: the importer dropped bones.

**Adopt:** `bip01` naming, facial bones, and per-armour-piece bones. Clips then retarget
from any source that also uses Biped, and ours stay portable.

## 2. Sockets — markers parented to named bones, typed by gameplay function

`DATAMRKS` in the same file pairs each marker with a bone:

| marker | bone | type |
|---|---|---|
| `marker_footfall_left` | `bip01 l foot` | — |
| `marker_footfall_right` | `bip01 r foot` | — |
| `mrk_grenade_launch` | `bip01 l hand` | `field_of_fire` |
| `marker_synckill_start_loc_sk` | — | `synckill` |
| `marker_fx_repair` | — | `field_of_fire` |

**Adopt:** weapons and effects do not weld to the mesh; they attach at **named markers on
specific bones**, with a type tag the engine reads. Our pipeline has no marker system at
all — the rifle is a mesh group. That is why gear cannot be swapped.

## 3. Mesh — one mesh with material groups, not many objects

The file contains **one `FOLDMESH`** with `FOLDMGRP` groups and material binding chunks
(`DATAMSD`, `FOLDMSBP`). The unit is not a set of separate objects in the engine's sense;
the "parts" are **material groups inside one mesh**.

**Adopt:** stop shipping 12 separate mesh nodes. Use one mesh with material groups and
smooth skin weights. This also removes the seams our object-split introduced and lets the
body deform continuously at elbows and knees.

## 4. Animation — a motion tree (state machine), not a clip list

`728 .motiontree` files, structure from
`race_chaos/projectiles/bile_spray/bile_spray.motiontree`:

```
FOLDMTRE → FOLDNODE (<rootnode>) → DATADTBP (damage_state:
   healthy | light_damage | heavy_damage | wreck)
        → FOLDEVCT (events) → DATAACTN (actions:
             startup_bile, fx_attach, fx_weapon_fire\...\ch_bile_flamer_projectile,
             position, self)
```

Lessons:
- Clips are selected by a **state machine** keyed on damage state and gameplay events.
- Actions carry **event payloads** (`fx_attach` names an effect and a position).
- What we call "animation layers" is this graph: state → clip → event.

**Adopt:** a small state graph (idle / aim / fire / reload / cover / hit / death, per
damage state) with named events, instead of 31 clips in a flat NLA list. The clips we
already have are the leaves of that tree.

## 5. Materials — per-group channel set, and flat colour is legitimate

Texture naming across 8,738 `.dds`: `dif` 3,796 · `spc` 3,607 · `nrm` 3,540 · `ocl` 1,661
· `tem` 1,392 · `drt` 862 · `emi` 671 · `scarmask` 263.

But the shipped unit we imported carries **`armour_primary` as a flat colour with no
texture at all**, and only `weapon_palette` textured (256²). Measured earlier: `spc` RGB
mean 3/255 with a constant gloss alpha 57 — a spec/gloss workflow, not metal/rough.

**Adopt:** author per group; flat colour + AO is legitimate for armour and is what the
reference actually does. Reserve textures for the parts that need them (weapons, faces,
cloth patterns). Use the `tem` mask for faction tinting.

## 6. What this changes in our pipeline

| Our current step | Should become |
|---|---|
| Split the shell into 12 objects | **one mesh with material groups**, smooth weights |
| Rigid 1.0 weights per part | smooth weights at joints, rigid on armour plates |
| Rifle as a mesh group | **marker on `bip01 r hand`**, gear attached at runtime |
| 35-bone rig | `bip01` Biped naming, facial + kneepad bones |
| 31 clips in a flat list | **state graph with damage states and named events** |
| Projected diffuse only | per-group: flat colour + AO for armour, 256² for weapons, `tem` mask for tint |

The single biggest correction: **the reference does not separate parts into objects, and
it does not need normal/AO maps to look right.** It separates *material groups* and
attaches gear at *bone markers*. That is a much smaller, cheaper structure than the one we
have been building — and it is why their units swap gear, blend at joints and animate
cleanly while ours fight us.
