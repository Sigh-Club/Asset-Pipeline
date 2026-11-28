# Part library — weapons, armour, heads, accessories

> Derived 2026-11-28 from the shipped wargear tree at
> `Projects/Decompilor/work/dow2-retribution/sga/000_data/DATA/art/race_*/troops_wargear/`.
> This is the layout the reference games actually use, and the one our own kit should
> copy. Every unit in those games is assembled from this library — nothing is modelled
> per unit from scratch.

## 1. The library layout, as shipped

```
troops_wargear/
├── armour/           20 slots per faction  — per unit type × tier
├── heads/            22 slots              — per unit type × tier, plus variants
├── accessories/      10 slots              — backpacks per unit × tier
├── weapons_ranged/   18 families
└── weapons_melee/    15 families
```

Chaos (a representative faction) ships:

| Category | Contents |
|---|---|
| **armour** | `chaos_marine_common` · `chaos_marine_rare` · `chaos_marine_epic` · `chaos_lord_common` · `chaos_lord_rare` · `chaos_lord_epic` · `chaos_lord_chest_unique` · `chaos_sorcerer_common/rare/epic` · `bloodletter` · `chaos_aspiring_champion` |
| **heads** | `chaos_marine_common/rare/epic` · `chaos_aspiring_champion_common/rare/epic` · `bloodletter_head01/02/03` · `bloodletter_head_leader` · `bloodletter_random` · `chaos_great_unclean_one` |
| **accessories** | `chaos_marine_backpack_common/rare/epic` · `chaos_sorcerer_backpack_common/rare/epic` · `heretic_backpack_common` · `plague_marine_backpack_common/rare/epic` |
| **weapons_ranged** | `bolter_common/rare/epic` · `bolt_pistol_common/rare/epic` · `autogun_heretic_common` · `autopistol_heretic_common` · `chaos_heavy_bolter_common` · `chaos_autocannon_common` · `chaos_lascannon_common` · `chaos_melta_pistol` · `chaos_missile_launcher_common` · `combi_flamer_common` · `grenade_launcher_common` · `blighted_bolter` · named variants (`bolter_unforgiving_truth`, `bolt_pistol_of_baal`, `bolt_pistol_coming_doom`) |
| **weapons_melee** | `chainsword_common/rare/epic` · `chainsword_rare_black_rage` · `chainsword_rare_blade_of_ulyus` · `chain_axe_common` · `daemon_sword_common` · `power_sword_common` · `power_sword_chaos_lord` · `force_weapon_common` · `doublehand_mace_common` · `hellblade_common/rare` · `lightning_claws_common` · `plague_champion_powerfist` · `great_unclean_blade` |

Eldar ships 34 weapon models on the same pattern; Tyranid and Ork equivalents exist
(`big_shoota_common`, `big_shoota_nob_rare`, `burna_common`, `burna_nob_rare`,
`deffgun_beamy_common`, `carnifex_claws`, `carnifex_scything_tail_common/rare`).

## 2. Three structural rules this proves

1. **Every part is a family with a tier ladder** — `_common`, `_rare`, `_epic`, plus named
   uniques (`_unforgiving_truth`, `_black_rage`). The silhouette is shared; the detail is
   re-authored per tier. This is the same ladder as the unit promotion system.
2. **Heads have variants** (`head01/02/03`, `_leader`, `_random`) — variation comes from
   swapping parts, not from re-rigging.
3. **Weapons carry their own animations.** `chainsword_common/animations/chainsword/`
   exists in the tree: a melee weapon ships its own animation set, separate from the
   unit's. That is how a chainsword swing differs from a power-fist swing on the same rig.

## 3. Measured budgets (do not exceed)

From `docs/UNIT_KIT_METHODOLOGY.md` §2 (measured on the shipped `.model` corpus) and the
imported GLBs:

| Slot | parts measured | min | median | max |
|---|---|---|---|---|
| armour | 31 | 32 | **2,486** | 5,590 |
| head | 19 | 222 | **948** | 2,248 |
| backpack | 8 | 254 | **308** | 910 |
| gun | 13 | 136 | **190** | 432 |
| sword | 15 | 125 | **264** | 569 |

The imported `bolter` mesh measures **162 triangles**. A weapon is a *small* asset: if a
new weapon exceeds ~430 tris it is outside the reference range.

## 4. Attachment — sockets, not welds

Weapons attach at markers parented to named bones, measured in the shipped model files:

| marker | bone | type |
|---|---|---|
| `mrk_grenade_launch` | `bip01 l hand` | `field_of_fire` |
| `marker_footfall_left` | `bip01 l foot` | — |
| `marker_footfall_right` | `bip01 r foot` | — |

Our equivalent: a `mrk_weapon_r` marker on `hand_R`. A weapon part is bound 100 % to the
hand bone (or parented to the marker) — never merged into the body mesh. The reference GLB
proves the split: `dow_chaos_chaos_marine.glb` contains two mesh nodes, `bolter` and
`dow_chaos_chaos_marine`, with separate materials.

## 5. Authoring recipe for a new part

Follow this and the result will be in-band:

1. **Silhouette first.** Draw the shape in 2–3 views. Decide what reads at 64 px: a
   bolter reads by its box magazine and muzzle; a chainsword by its tooth row. Model that
   first; add nothing that will not read.
2. **Build it as a separate object** at the measured budget (gun ≤ 200 tris, sword ≤ 270,
   head ≤ 950, armour ≤ 2,500).
3. **Flat-shade it.** The reference is flat-shaded hard surface; smoothing hides edges.
4. **UV at the reference density**, one 256² texture for a weapon (the shipped bolter uses
   one 256² map).
5. **Material**: painted surfaces are dielectric (metallic 0, roughness 0.55–0.7); bare
   metal is metallic ≈ 1 with near-black diffuse. Do not make painted armour chrome.
6. **Bind it to the hand bone** with weight 1.0, or parent it to `mrk_weapon_r`.
7. **Gate it**: `python3 tools/glb_contract.py <part>.glb --kind prop` for standalone
   parts, or `--kind unit` for the assembled unit.
8. **Equip it with data**, not by re-modelling: a unit's wargear list names part IDs, and
   the assembler resolves them. That is how `render_models` works in the shipped files.

## 5b. Modern real-world references — our concept art uses modern weapons, not 40k

The IoA line-infantry sheet shows a modern tactical soldier: plate carrier, camo
trousers, helmet, and a **modern assault rifle**, not a bolter. So the reference set for
*shapes* must be modern military, while the shipped games remain the reference for
*structure and budgets*.

Sources, in order of usefulness:

| Source | What it gives | Licence | Friction |
|---|---|---|---|
| **Quaternius — Ultimate Guns Pack** (40 guns, FBX/OBJ/Blend) | real-world types: AK-pattern, M4-pattern, pistols, revolvers, shotguns, snipers, SMG, minigun | **CC0** — free for commercial use | none; direct Blender import |
| Kenney — Weapon Pack | low-poly weapons, same era fidelity | **CC0** | none |
| Sketchfab CC0 filter | specific real weapons (SCAR, MP5, SVD) | CC0 per asset | account needed |
| **CS2 / CS:GO** via Blender Source Tools | the most accurate real-world proportions (AK-47, M4A4, AWP, Deagle, MP9) | Valve asset terms (fine as *reference*) | needs `io_scene_valvesource`, MDL/VMT handling |
| XCOM 2 (already extracted) | **buildings only** in our import — environment reference, not weapons | — | none |

**Consequence for the family list:** our families are modern, not 40k. A bolter/chainsword
family is still allowed (it is our setting's flavour), but the default roster should be
built from modern silhouettes: rifle, carbine, SMG, DMR, shotgun, pistol, LMG, launcher,
knife, machete, sledge.

The CC0 packs are also legal base meshes: CC0 imposes no attribution and no share-alike,
so a Quaternius gun can be imported, reshaped to our silhouette and retextured as our own
part without any licence obligation.

## 6. What we build for IoA

Start with the families the roster actually needs, in this order:

| Family | Modern reference shape | Structural analogue | Budget |
|---|---|---|---|
| `rifle_common` | AK/M4-pattern assault rifle | `bolter_common` | ≤ 200 tris |
| `carbine_short` | short-barrelled carbine | `bolter_common` | ≤ 190 |
| `smg` | MP5/UMP-class | `bolt_pistol_common` scaled | ≤ 180 |
| `dmr` | SVD/M14-class | `bolter_rare` | ≤ 230 |
| `shotgun` | pump/auto shotgun | `combi_flamer_common` | ≤ 220 |
| `pistol_common` | service pistol | `bolt_pistol_common` | ≤ 160 |
| `lmg` | SAW/M249-class | `chaos_heavy_bolter_common` | ≤ 430 |
| `launcher` | RPG/grenade launcher | `chaos_missile_launcher_common` | ≤ 300 |
| `knife` | combat knife | `chainsword_common` | ≤ 120 |
| `machete` | cleaver/machete | `chain_axe_common` | ≤ 180 |
| `sledge` | sledge/thunder-hammer shape | `doublehand_mace_common` | ≤ 270 |
| `helmet_common` / `_rare` / `_epic` | `chaos_marine_common/rare/epic` | ≤ 950 |
| `chest_common` / `_rare` / `_epic` | same | ≤ 2,500 |
| `pack_common` | `chaos_marine_backpack_common` | ≤ 310 |

Each family gets `_common`, `_rare`, `_epic` tiers re-using the same silhouette, exactly
as the reference does. That is ~30 parts total for a full roster — not 49 bespoke units.

## 7. Why this is the correct method, and not a shortcut

Humans built these libraries in 2009 with 3ds Max, a 256² texture budget and no AI. The
work is: decide the silhouette, model it within the budget, flat-shade, UV, bind to a
hand bone. Nothing in that list needs a GPU, a generator or a 24 GB card — it needs the
part to be *designed* once and then reused.

Reconstruction from a 2D sheet cannot produce this structure: it produces one fused shell
per unit, with no parts to swap, no tiers, and the weapon welded into the chest. The part
library is how the games were actually built, and it is what we should build.
