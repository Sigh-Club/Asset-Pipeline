# Free asset sources — CC0 libraries we can build from

> Verified 2026-11-28. Every entry below was licence-checked on the source page, not
> assumed. **CC0 means public domain: no attribution, no share-alike, commercial use
> allowed, and — critically — the mesh may be used as a *base* and reshaped into our own
> part without any obligation.** That is why CC0 sources are preferred over "free" ones.

## 1. Weapons

| Source | Contents | Licence | Formats |
|---|---|---|---|
| **Quaternius — Ultimate Guns Pack** | 40 guns: AK-pattern, M4-pattern, pistols, revolvers, shotguns, snipers, SMG, minigun | **CC0** | FBX, OBJ, Blend |
| Quaternius — Animated Guns Pack | guns with animation | **CC0** | FBX, Blend |
| Kenney — Weapon Pack / Blaster Kit | stylised low-poly weapons | **CC0** | GLB, FBX, OBJ |

## 2. Characters and rigs

| Source | Contents | Licence | Notes |
|---|---|---|---|
| **Quaternius — Animated Men / Women** | rigged, animated humanoids, low-poly | **CC0** | ready-made rigs and clips |
| Quaternius — Animated Knight / Monster / Zombie / Robot / Mech | the same for other body classes | **CC0** | |
| **MakeHuman / MPFB2** | parametric humanoid base meshes with real anatomy | **CC0** | already used by `mpfb_unit_build.py` |
| **Mixamo** (Adobe) | auto-rig + 2,500+ animation clips | free with account | best clip library; export FBX |

## 3. Environment — nature, terrain, foliage

| Source | Contents | Licence |
|---|---|---|
| **Quaternius — Nature / Plants / Survival packs** | trees, bushes, rocks, grass cards, logs | **CC0** |
| **Kenney — Nature Kit** | trees, rocks, ground tiles, plants (verified CC0 on the asset page) | **CC0** |
| **Poly Haven — models** | realistic trees, rocks, terrain pieces | **CC0** |
| ambientCG | ground and foliage **textures** (PBR, up to 4K) | **CC0** |

## 4. Environment — buildings, city, interiors

| Source | Contents | Licence |
|---|---|---|
| **Quaternius — Buildings Pack, City MegaKit** | modular buildings, streets, props | **CC0** |
| **Kenney — City Kit (Roads / Commercial / Suburban)**, Building Kit, Furniture Kit | modular city and interior kits | **CC0** |
| Poly Haven | architectural models and materials | **CC0** |

## 5. Props, signage, set dressing

| Source | Contents | Licence |
|---|---|---|
| Kenney — Furniture Kit, Food Kit, Prototype Kit, Space Kit | props, crates, signs, furniture | **CC0** |
| **poly.pizza** | aggregator of CC0/CC-BY low-poly models (Kenney, Quaternius, Poly archive) | per asset, filter CC0 |
| Quaternius — Survival, Fantasy, Sci-Fi packs | set dressing | **CC0** |
| OpenGameArt (filter: CC0) | mixed community assets | per asset |

## 6. Textures, materials, lighting

| Source | Contents | Licence |
|---|---|---|
| **ambientCG** | thousands of PBR material sets (albedo/normal/rough/metal) up to 4K | **CC0** — explicitly "free to use without attribution" |
| **Poly Haven** | HDRIs, textures, models | **CC0** — "effectively Public Domain" |
| CC0 Textures (now part of ambientCG) | same library | **CC0** |

## 7. Rules for using them

1. **CC0 assets may be shipped as-is or reshaped.** No credit required. Keep a ledger
   anyway (`assets/SOURCES.md`): URL, licence, date downloaded, what we used it for.
2. **CC-BY needs credit** — allowed, but record the exact attribution string in the ledger
   and in the game's credits screen.
3. **Never mix licences silently.** If a pack is "free for personal use", it is not ours
   to ship in a commercial game — check before importing.
4. **Reshape for identity, not for legality.** CC0 lets us ship a Quaternius tree
   untouched, but our factions need their own silhouette: apply `proportion` /
   `silhouette` / `respec` (docs/UNIT_KIT_METHODOLOGY.md §3) so the result reads as IoA.
5. **Budget them like authored parts.** A CC0 tree that is 8,000 tris is not automatically
   in-band — measure it and decimate/rebuild to the measured budgets
   (docs/PART_LIBRARY_SPEC.md §3).

## 8. What this changes about our workload

The parts we were going to model from scratch already exist, CC0, in the right fidelity
band:

| Need | Instead of modelling | Use |
|---|---|---|
| Modern rifles, pistols, shotguns | 11 weapon families from zero | Quaternius Ultimate Guns → reshape 4–6 |
| Trees, grass, rocks | hand-modelling foliage | Quaternius Nature / Kenney Nature Kit |
| Buildings, walls, streets | blockout then detail | Quaternius Buildings, Kenney City Kit |
| Signs, crates, barrels, furniture | one at a time | Kenney prop kits |
| Ground and wall materials | authoring PBR sets | ambientCG, Poly Haven |
| Humanoid base bodies | sculpting | MPFB2 (CC0) |
| Animation clips | keyframing everything | Mixamo + Quaternius animated packs, retargeted to the `bip01` rig |

The work that remains ours is the part that was always ours: **silhouette design, faction
respec, budgets, the rig, and the assembly**. The raw geometry is free.
