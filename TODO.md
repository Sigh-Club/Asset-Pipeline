# Asset-pipeline — live work tracker

**Updated 2026-11-24 (generation programme restated).** This is the actionable list, and it is the honest
one: what works, what is partial, what is broken, and the measurement that decides each.

## The goal, and the line we are drawing

**Ship assets we generated ourselves.** Every shipped unit, prop and clip produced in this repo from our
own concept art — geometry, UVs, materials, rig, clips — and IP-clean.

**The quality target is the DoW2/XCOM2 reference bar, measured** — `docs/STYLE_BANDS.md` §1b: 3,000–7,000
tris at LOD0, flat team colour + baked AO, one 256² weapon texture, 35-bone humanoid, 9 shipping clips
(31 target, 126 stretch). Implemented as the `dow2_bar` profile. The AAA-PC band (80–120k) is an industry
reference and a hero-asset option, **not** the roster bar. Owner directive 2026-11-28.

**Choice (not Rejected): the reference corpus is a yardstick, not the product.** DoW2 and XCOM2 files stay
imported — as the quality benchmark, the calibration corpus for training, and the playable fallback — but
a unit that ships with borrowed geometry or borrowed clips is a **benchmark, not a delivery**. Because: the
IP question is the one thing a 24 GB card cannot fix, and we already own the measured yardstick (85–95 %
per unit, §2). Revisit when every roster role has an in-house unit scoring at or above the imported unit
it replaces; the corpus can then be pruned to calibration-only.

**Hardware envelope until ~Q1 2027: 8 GB VRAM, 31 GB RAM.** Every stage in Track A must have an 8 GB path.
Time is the currency we have; money is not. The 24 GB card is a **speed purchase, not an unlock** — the
evidence for that claim is A0.1, and it is the single most important correction in this document.

## Live status — 2026-11-24

**Generation, measured today.**

| stage | state | measurement |
|---|---|---|
| shape (2mv / 2mini) | **works on this card** | 4.5 GiB peak, 96–131 s, seed 7, octree 384; helmet 690 550 verts / 1.38 M faces, rifle watertight 124 871 verts |
| spec sheet → multiview input | **works** | `tools/img23d/panel.py`, documented in `docs/IMG23D.md` |
| texture: render pass | **works** | 11 s, 6 normal + 6 position maps |
| texture: diffusion pass | **OOM, 20 MiB short** | weights 4.48 GiB resident; forward peak 5.80–6.59 GiB; card has 6.3–6.5 GiB free with the desktop up. View slicing at 3 and 4 views did **not** help — residency dominates, not activations |
| texture: bake pass | not reached | — |
| UV / decimate / rig / LOD / bake / assembly | **no VRAM wall** | CPU-capable; bake measured 5.4 s / 9.3 s |
| AAA-PC assembly | **works** | §0: 120 000 tris, 1 366 px/m, per-part bakes, sockets, `aaa_pc` PASS |
| vision gate | **certified** | 7.0 across five features, defect list empty |
| albedo | **the art gap** | library composite × tint; not an authored set |
| clips | **borrowed** | 9 clips transferred from the reference corpus |
| **sheet → master mesh** | **works** | `tools/sheet_to_mesh.sh`: line-infantry sheet → 163 492 verts, watertight, 158.6 s; reads as the unit |
| **review render** | **protocolised** | `tools/blender/render_review.py` + `docs/RENDER_PROTOCOL.md`: 4 views in 1.0 s; no bespoke preview scripts |

**Art generation — vendor access lost 2026-11-24, replaced locally 2026-11-28.**
The vendor that supplied Gemini image access ended it after ~11 months of an 18-month term.
**That is no longer a blocker:** a local ComfyUI service now runs on the workstation's 3070 Ti and on
Longman — measured **15.1 s** for a 1024² 20-step SDXL image, plus VTracer, RealESRGAN and `rembg`.
See `docs/GENERATION_SERVICE.md`. The 8 GB card *does* run a local model at usable quality; it does not
run TRELLIS.2 at full decoder resolution without the block-offload patch, which is now in place. Everything below still
works: the 54 sheets we already have, the 70 unit cards, the laws, the gate, and the whole 3D/render pipeline.
The programme is now **pipeline-first**: finish what the existing sheets can produce, and treat new generation
as an unblocked-by-us problem to solve later.

**What is unaffected (do not stall on the vendor):** sheet → master mesh (running for all 25 units now), review
renders, UV/decimate/rig/LOD/assembly, the AAA-PC route, bakes, the vision gate, the docs and their 9/9 gate,
the PBR material library (`assets/materials/grimdark_scifi` + `derive_maps.py` derive their own maps — no
generation), the parametric prop builder, the DoW2 reference corpus, the board/plot generator.

**What the loss actually costs:** no *new* unit sheets beyond the 54 we own; the environment batch (9 ground
materials, 9 vistas, 7 cover sets) is paused with prompts written and ready; the 45 units with no sheet stay
spec-only cards until access returns.

**Original note, kept for the record:** Sheets live in
`~/Downloads/gemini/HQ IOA/`, foldered by faction, named `<faction>__<unit>__<nn>.png`, manifest in
`_rename_manifest.json`. Measured coverage: Iron Directorate 23 sheets (8 of 10 units), Wreckstorm 31
(12 of 12), Concord 9, Cinderborn 1, Bloom 1, Revenants 1, Corsairs 1, plus 12 unmapped utility/biomech
sheets for Directorate logistics and Forge/Hive props.

Queue and corrections: `output/gemini/_RENDER_QUEUE.md`; prompts persisted in `output/gemini/_prompts/`.
Priority 1 on resume (6 gens, prompts corrected and ready): `ironclad_warden` and `ashrim_raiders` never
ran, and four sheets must be re-run because the art was wrong — Pathfinder drew **two barrels** (one gun
only), the jump troops (`assault_breachers`, `storm_talons`) were drawn as riflemen when **jump troops are
melee troops** (maul and powered talons), and `suppression_team` came back rifle-shaped when it is an
**HMG/heavy autocannon**. Canon records these as R13 and R14; `maul` was added to the weapon families.

**The sheet → mesh chain is PROVEN and needs no quota.** `tools/sheet_to_mesh.sh <sheet> <unit-id>` cuts
the orthographic views (`tools/img23d/split_sheet.py`) and builds a master mesh. Measured on the Iron
Directorate line-infantry sheet: 158.6 s, 163 492 verts, watertight, and the review render reads as the
unit. The review render itself is `tools/blender/render_review.py` — **1.0 s for four views** — and it is
the only review entry point: protocol, verified environment traps and measured costs in
`docs/RENDER_PROTOCOL.md`. Do not write another preview script.

---

## Contents

`START HERE` (tomorrow, in order) · `A0–A8` in-house generation programme · `Track B` reference corpus ·
`R0` AAA tier (built) · `R1` two tracks · `R2` reference-corpus state · `R2b–R2c11` map/prefab records ·
`R3` ordered next work · `R4` testing · `R5` commands · **`R7` render protocol and state** ·
**`R8` asset map: every work item, state, evidence** · `R9` standing rules

# START HERE — tomorrow's session, in order

Nothing in steps 1, 3 and 3a needs image generation — they are the whole job now. Step 2 (six Iron Directorate
sheets) and step 3b (the environment batch) are **paused until access is restored or replaced**; their prompts
are written and waiting.

**First command of the session** (proves the docs still agree before anything is built):

```bash
python3 tools/spec/check_faction_docs.py      # must be 9/9 PASS
```

## 0. Read, in this order (30 minutes, no GPU)

1. `docs/game-design/ASSET_CANON.md` — the register, the five faction construction laws, the kit vocabulary,
   the 14 recorded defects. Every card and every prompt obeys it.
2. `output/gemini/_RENDER_QUEUE.md` — coverage, the queue, the corrections.
3. `docs/RENDER_PROTOCOL.md` — the render commands and the traps that cost time on 2026-11-24.
4. `docs/IMG23D.md` § "Spec sheet → master mesh" — the chain and its seven traps.
5. `docs/game-design/factions/<faction>_FACTION_KIT.md` for whichever faction is being worked.

## 1. Review the backlog (no quota, 1 hour)

25 sheets arrived unread because the image budget was hit. Before generating anything:
build one contact sheet per faction folder and read it against that faction's law.

```bash
cd ~/Downloads/gemini/HQ\ IOA/iron_directorate
magick montage *.png -tile 6x -geometry 400x225+4+4 -background '#222' /tmp/contact_id.jpg
```
Check, per sheet: the faction law (salvage for Wreckstorm, regulation markings for the Directorate, ledger
marks for Cinderborn, countdown glyphs for Revenants, dispersal organs for Bloom, chassis manufacture for
Concord), size order, and **one weapon per figure**.

## 2. Finish Iron Directorate (6 generations, prompts ready and corrected)

`output/gemini/_prompts/`: `id_ironclad_warden.txt`, `id_ashrim_raiders.txt` (never ran);
`id_pathfinder_scouts.txt` (one gun — it drew two barrels), `id_assault_breachers.txt` (breaching maul, no
rifle), `id_storm_talons.txt` (powered talons, no carbine), `id_suppression_team.txt` (HMG, not a rifle).

```bash
tools/review/gemini_ask.py --prompt "$(cat output/gemini/_prompts/id_ironclad_warden.txt)" \
  --save-images output/gemini/id_ironclad_warden --max-wait 480 --stable-s 12
```
Then copy into `~/Downloads/gemini/HQ IOA/iron_directorate/iron_directorate__<unit>__<nn>.png`.

## 3. Push what exists through the mesh chain (no quota, GPU only)

54 sheets already exist. Each is one command and ~3 minutes of GPU:

```bash
tools/sheet_to_mesh.sh "$HOME/Downloads/gemini/HQ IOA/iron_directorate/iron_directorate__line_infantry__01.png" line_infantry
# then look at it, always:
tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \
    --glb output/sheets/line_infantry/front.glb --out output/sheets/line_infantry/review
```
Record which units produce a mesh that *reads* as the card and which do not. That is the measurement the
shape stage has never had per unit.

## 3a. Weapon / kit completeness pass — do this before any new faction batch

The Discord showcase described every sheet as carrying weapons. It was an overclaim: **Chrono Revenants'
`sepulchre_warden` sheet shows four clean views with no gauss rod at all**, and the card specifies one. Most
other OCR flags are weapons drawn but unlabelled.

1. Eye-check the flagged list in `output/gemini/_WEAPON_AUDIT.md` — contact sheet per faction, one read each.
2. Re-run the confirmed-absent sheets with the weapon named in the prompt. **Chrono Revenants first** — it is
   the faction currently showcased with no weapon.
3. Drawn-but-unlabelled sheets are acceptable for now: the 3D stage reads the drawing, not the text.

**Rule now binding (`ASSET_CANON.md` §3.7a):** every unit sheet shows and labels the card's weapon, in the
views where the card says it is carried. An unarmed render becomes an unarmed mesh, and the mesh is what ships.

## 3b. Environment batch — PAUSED (no image access; 9 gens of prompts ready and waiting)

The board art is the **borrowed** part of the project: 904 props from the reference corpus, **1** ground
tile, 6 authored parcels against 172. Under the IP rule that is a Track A gap. 25 environment prompts are
already written in `output/gemini/_prompts/env_*.txt`.

**Stage 1 (do this before more units):** 9 seamless ground materials, one per biome — it unblocks every
biome at once and feeds the PBR library directly with no 3D step.

```bash
for b in hive_underhive forge_manufactorum death_catachan desert_tallarn ice_valhallan \
         waste_ash agri_crop shrine_processional daemon_warp_scar; do
  tools/review/gemini_ask.py --prompt "$(cat output/gemini/_prompts/env_ground_$b.txt)" \
    --save-images "output/gemini/env_ground_$b" --max-wait 300 --stable-s 8
done
```
Gate: `seam_score` from `derive_maps.py` plus a 2x2 tiled preview — a seam that only appears when tiled is
the failure mode. Then Stage 2 = 9 vistas, Stage 3 = 7 faction cover sets (the 0.64/0.96/1.6 m ladder in
each faction's language), then decals, modular kits, prop families, board targets. Full staging, counts and
the per-asset-class rule that **environment sheets do not go through `sheet_to_mesh`**:
`output/gemini/_RENDER_QUEUE.md` § Environment.

## 4. Then the faction batches, one per window

Cinderborn (11, needs the ledger field on its cards first) → Concord (8) → Bloom (8) → Revenants (7,
needs the countdown field) → Corsairs (7). Family sheets are not unit sheets: crop by hand.

## 5. Still open, needs the owner (do not invent)

`warp_riders` (mounted or beast-pack), `tomb_obelisk` (emplacement or map prop), `neon_runner` (skimmer or
foot), `hulk_frigate` (map hazard or unit). Roster balance rows for the Concord chassis/drones/choir and
the Wreckstorm beasts are deliberately unset.

## Do not, tomorrow

- Do not write a fifth preview script — add a flag to `render_review.py`.
- Do not fuse the three-quarter hero view into the shape stage.
- Do not treat a family sheet as a unit sheet (the splitter warns; heed it).
- Do not re-run the shape stage to fix materials — the master has no texture by design.
- Do not invent roster ranges to fill a table.
- Do not generate against a card that has not had its faction law field added.

---

**The cause is granularity, not the card.** Measured from our own checkpoint: the paint UNet is 3.65 GiB
(`unet` 2.09 + `unet_dual` 1.65), its **largest single tensor is 56.2 MiB**, its largest block group
1 204 MiB. We make the *whole net* the atomic unit, so we fail by 20 MiB while the smallest thing that
could be resident is 65× smaller. The ecosystem answer is block streaming from pinned RAM — `mmgp`
(stated floor 6 GB VRAM / 24 GB RAM), `Hunyuan3D-2GP` ("less than 6 GB"), ComfyUI `--lowvram`, and
JITBlockSwap (~0 cost when compute-bound; per-op casting is ~20× slower). Confirmed on this exact model
in the official repo's issue #15, running at 11 GB. **A1 is that work and it is the top of the list.**

**Track B, done this cycle: plot layer.** `tools/dow2/generate_plot.py` generates a board in the reference's
layout grammar — road modules, parcel lots with alleys, continuous frontages, kerb cover at the plot
type's measured density, a paved lane from the shipped decal kit — and refuses to write a board that
breaks its invariants. Seven plot types are in the catalogue (`plot_citycenter_1` … `plot_rooftops_1`),
the backend prefers them (`stagedboard.Pick`), and the demo rotates through them.

Measured: cover within 2% of each type's target, 0 sealed pockets on every board, longest sightline 26
cells at a 0.53 long-sightline share, 22 authored boards gated to "no unreachable ground". Decision
record: `docs/BOARD_3D_GRID.md` §4b.

---

# Track A — in-house generation (the product)

The order below is the order. Each item states its gate and its falsifier, and no item is "done" on a
successful run alone. Track B (§2 onward) continues in parallel; it is not a prerequisite for any A item.

## A0. The granularity law — governs every task in this track

> **No stage may hold a whole model, a whole grid or a whole atlas.** Every stage makes the *smallest
> streamable unit* its atomic unit, reports peak VRAM and wall time in its own log, and writes a manifest
> per run (input hash, settings, peak, output hash). A stage that cannot state its peak is not finished.

This is not a style preference. Every OOM this repo has recorded is the same fault: whole weights, whole
XYZ cube, whole atlas. The mechanisms, in order of preference:

| mechanism | lossless? | cost | where it is used |
|---|---|---|---|
| **stage split** (separate processes, files between) | yes | one process spawn per stage | `tools/img23d/paint_split.py` render/diffuse/bake — built |
| **block streaming** (pinned RAM → GPU per block, async) | yes — same fp16 tensors, only locality changes | PCIe round trips; ~free when compute-bound, tens of minutes when not | mmgp, ComfyUI lowvram, JITBlockSwap; **not built here** |
| **tiling** (texture / bake / grid / super-res) | yes if seams are masked and verified | linear in tiles | `tiles.py`, per-part bakes; needs a seam gate |
| quantisation (INT8/FP8/GGUF) | **no** — numerical drift | cheap | last resort; conv-UNets quantise badly (city96, primary) |

### A0.1 The claim this document rests on, and its evidence

| claim | evidence |
|---|---|
| the vendor's 21 GB texture figure is a *one-shot* figure, not a capability | Hunyuan3D-2.1 README states 10 GB shape / 21 GB texture / 29 GB both; we already run shape in 4.5 GiB and texture weights in 4.48 GiB |
| a model can run with less VRAM than its weights | accelerate, *big model inference*: "run any size model … as long as the largest layer fits on your GPU"; our largest layer is 56.2 MiB |
| the community has already done it for this model | Hunyuan3D-2GP ("less than 6 GB VRAM"), mmgp (min 6 GB VRAM / 24 GB RAM), official issue #15 confirmed working at 11 GB |
| granularity, not the technique, decides the speed | JITBlockSwap: 12.3 s/it block-swap vs ~4.5 min/it for per-op casting, same job |
| streaming costs nothing when compute-bound | JITBlockSwap, measured: 28–29 s/it either way on a 14B model that does not fit |

**Falsifier for the whole track:** if a streamed run produces a measurably different image from a
whole-resident run of the same seed (bit-comparable albedo after a fixed seed, or a VLM A/B preferring the
resident one), then streaming is not lossless *in this pipeline* and the card becomes an unlock after all.
Run that A/B in A1.5 and record it either way.

## A1. Unlock the texture stage on 8 GB — the top priority

Target: `paint_split.py bake` completes and writes a painted GLB for `line_infantry` at ≤5.5 GiB peak.
Expected cost: 15–40 min per asset. That is acceptable; the card is not.

| # | task | gate |
|---|---|---|
| A1.1 | baseline capture (done 2026-11-24): `all` at 512/1024/2048/6 views; record peak, wall, failure point | recorded: 4.48 GiB after load, 5.80–6.59 GiB at forward, OOM 20 MiB |
| A1.2 | install `mmgp` in a scratch venv and drive `diffuse` through `mmgp.offload` at the lowest profile; pin RAM for transfers | peak VRAM ≤5.5 GiB **and** the albedo views written |
| A1.3 | fallback if mmgp fights the custom pipeline: block-swap the `down_blocks` / `mid_block` / `up_blocks` lists on both UNets with pinned async H2D, 1–2 blocks live (reference: JITBlockSwap) | same gate; block count is the knob, recorded per run |
| A1.4 | lossless extras, each measured separately: attention slicing, VAE tiling, text encoder in 8-bit, dino already on CPU | each must show its own residency delta, or it is removed |
| A1.5 | **the A/B that decides A0.1**: same seed, streamed vs whole-resident (borrow a bigger card, or run whole-resident with the desktop closed if it fits); compare albedo and let the vision gate judge | recorded verdict, either way; if no whole-resident run is possible, say so and use the best reduced-view run as the control |
| A1.6 | bake pass on the streamed output; per-part texture at the texel floor | painted GLB; `glb_contract --kind aaa_pc` PASS; vision gate ≥ the library-composite baseline (7.0) |

Risks to state up front: mmgp's RAM floor is 24 GB and this box has 31 GB with ~23 GB available, so the
desktop (browser) has to go during a run, and pinned memory may need disabling if it fights the driver.
If A1 lands at 25 min/asset, that is a **success**, not a compromise — a 24 GB card would buy ~20 minutes
back, nothing else.

## A2. Albedo without the texture model — parallel, zero VRAM

Do not let A1 block the art gap. Projection texturing is the Substance workflow and it is CPU-bound:
project the four reference views onto the per-part UV layout with a solved camera, bake to albedo, then
hand-fix the seams the projection cannot reach. `docs/ASSEMBLY_MODEL.md` §7.3c parked this for a real
reason (an orthographic bbox mapping cannot align a generated mesh to a flat drawing) — the fix is a
camera solve, not a bigger card.

Gate: per-part albedo at ≥1024 px/m, vision gate ≥7.0 with the material defects named and empty. Falsifier:
if a solved projection still misaligns by more than a plate width, fall back to per-part triplanar library
PBR with authored masks and say so.

## A3. Parts, not monoliths

The modular set already exists structurally (§0), but the parts are a **split** of one generated body, and
the rifle is skinned into the body because no rigid cluster exists at the hands. Both are provenance
defects, and they also cost VRAM per stage.

| # | task | gate |
|---|---|---|
| A3.1 | segment the generated mesh semantically (`Hunyuan3D-Part` / P3-SAM, open weights) and compare against the shipped-wargear route | parts re-pose independently; a pauldron that deforms with the shoulder is not a part |
| A3.2 | generate gear as its own objects (per-part generation at 8 GB is cheaper than one 1.4 M-face body) | per-part texel density ≥ the shared-atlas baseline; each part own budget, UV, bake, LOD |
| A3.3 | sockets carry the gear: rigid parts parented to `SOCKET_*`, deforming parts skinned | drift 0.0 across a clip; a variant is a manifest edit |

## A4. Quality by selection, not by luck

Generation is single-sample, single-seed today. The measured finding from the agent research
(`docs/AGENTIC_3D_RESEARCH.md` G3) is that distributing compute between generation *and* verification
beats one lucky roll — and with time as the currency, five candidates are affordable.

Gate: 5 seeds per asset, scored against the reference sheet by the certified vision gate, the best kept
with its score and seed in the manifest; tail sampling (keep the top 10 %, reject below p=0.10). Falsifier:
if the score spread across seeds is smaller than the gate's own repeat-noise, selection adds nothing —
measure the spread before building the harness.

## A5. In-house rig and clips — the most borrowed class

Nine clips currently arrive by transfer from the reference corpus. Animation is the last place where we
still ship someone else's work, and `docs/GENERATION_TRAINING_RESEARCH.md` §6 already states the route:
**retarget, do not train**.

| # | task | gate |
|---|---|---|
| A5.1 | retarget CC0 Mixamo clips onto the shared 22-bone rig; bake to NLA tracks | `glb_contract` clips present; render review against `docs/evidence/dow2-stance/` |
| A5.2 | author the 9-clip set (idle, walk, run, aim, fire, reload, hit, death, melee) on our rig | playback speed 1:1 with the intended duration; no borrowed clip in the shipped unit |
| A5.3 | procedural clips for proof only, never for shipping locomotion | recorded in the manifest as `provenance: procedural` |

## A6. Training — practise on the corpus, ship on our own renders

The decision is already written (`docs/GENERATION_TRAINING_RESEARCH.md` §1): train image/albedo/material
LoRAs; **do not** train shape; retarget motion rather than training it. What this programme adds is the
practice loop the owner asked for, with the IP line held:

| # | task | gate |
|---|---|---|
| A6.1 | manufacture a paired dataset from our own configs → Blender renders → exact captions (the "unfair advantage" factory, §9 of that doc) | 150–300 tiles, 20 held out, provenance per shard |
| A6.2 | train a tileable-albedo LoRA on a small Apache base (FLUX.2 klein 4B / Z-Image-Turbo 6B) | held-out set + `seam_score`; a blind A/B against the library that the vision gate scores |
| A6.3 | **calibration only**: train a second LoRA on renders of the reference corpus to learn what "good" looks like in latent space; never ship it | it must beat A6.2 on the corpus and lose to it on our own art, or the corpus is not teaching what we think |
| A6.4 | benchmark `Material Anything` (CVPR 2025) zero-shot against `derive_maps.py` on one mesh | adopt only if it fits 6 GB and beats the derived maps on the vision gate |

Hard limits, measured: the 8 GB card is not the training constraint — the 31 GB RAM is (§1). A training
run is scheduled like a render, one job at a time.

## A7. The milestone that ends the borrowed era

**A generated roster, live in test mode, with zero source-file geometry and zero borrowed clips.**

Gate, per unit: `glb_contract --kind aaa_pc` PASS · vision gate ≥ the imported unit it replaces · clips
authored (§A5) · provenance in the manifest naming **no** reference-corpus file · live at `localhost:8080`
with `UNIT_ASSET_REV` bumped and the served bytes matching disk.

First target: `line_infantry` (the measured best case, 95 % as an import — a fair yardstick). Then the
seven Phase-One roles in `AGENTS.md`. When all seven are in-house at or above their imports, Track B is
calibration-only and the IP question is closed.

## A8. Dead ends — do not chase (each measured or sourced)

| approach | why not |
|---|---|
| buy the 24 GB card first | it buys wall-clock and 4K-in-one-pass; it unlocks nothing that block streaming does not (A0.1) |
| quantise first (GGUF Q4 / INT8) to fit | conv-heavy UNets drift; city96 (primary): "quantization wasn't feasible for regular UNET models (conv2d)". Stream first, quantise last |
| whole-module offload (`enable_model_cpu_offload`) | it offloads the UNet as one 3.65 GiB object; when the forward needs it, all of it returns. No gain — measured here, twice |
| `enable_sequential_cpu_offload` as-is | the right granularity, but this custom pipeline dies on meta-device init ("META device type not an accelerator") — that is what mmgp exists to fix |
| reduce views / resolution to fit | measured 2026-11-24: 6 → 4 → 3 views left residency at 5.80–5.96 GiB. Activations are not the driver |
| per-tensor streaming | PCIe-dominated; ComfyUI's own lowvram path measured ~4.5 min/it against 12.3 s/it for block-swap |
| decimate a 1.4 M-face mesh to 12 000 | destroys the curvature the generator produced; the AAA tier exists precisely so we do not do this |
| train a shape model | 3.3B DiT, datacenter training; the fix is better input images and retopo |
| train an animation model | SMPL corpora then retarget anyway; retargeting is the cheaper path to 9 clips |

---

## Track B — the reference corpus (status and shortlist)

**Track B shortlist** (reference corpus — the yardstick and the fallback; the authoritative order is §3):

0a. **The reference kit is imported and a board is live on it.** `tools/xcom2/build_xcom_plot.py` lays the
   reference's own modules out on a boulevard plan and writes a board our engine loads: road modules
   (`cty_blvd_str_16x08_01` 15.36 x 7.68 m, `str_16x16`, `crn`, `t`, `int`), `BLDGKit_Wall` courses at
   2.56 m stacked to two storeys, kit floors, and its own low/high cover. Live at
   `imperium-of-ash.com/demo?combat=1&board=xcom_boulevard_1` (299 pieces, all `source: xcom2`; 460
   walkable cells, 24 cover cells, 4 units deploy).
   **Assembly is the next pass, and it is now only assembly:** wall runs need to tile without gaps, floors
   need sizing to the lot (the kit's floor piece is 34 m), and roofs need tiling from 5-6 m caps rather
   than dropped as one slab (a single cap read as a floating platform).
   Gate: a board a player reads as a street without being told what it is.

0b. **Import the reference game's own parts (working, first pieces in).**
   `tools/xcom2/import_pieces.py` drives UE Viewer (`~/tools/umodel/umodel`, needs a 32-bit libpng12 — the
   tool supplies one from `~/tools/umodel/lib`) to export a shipped piece to glTF, relinks its own DIF
   albedo in Blender, writes a GLB, and records the reference's metadata parsed from its own file names:
   `locov`/`hicov` is its low/high cover class and `NxM` is its footprint in tiles. Nine CityCenter pieces
   are imported and in `env_kit.json` (`source: xcom2`) with measured sizes — an ATM 0.73x0.64x1.25 m, a
   bench 1.84 m, a ladder 5.4 m. Next: the building and road pieces, then a plot built from them.
   Gate: a board drawn entirely from `source: xcom2` pieces.

0b. **Read a reference plot's plan from the SDK, and build that plan.** The method question the owner keeps
   asking ("copy the maps, then work backwards to fit the assets") is the right one, and it is not what we
   have been doing: we generate a plot from the reference's *statistics*. The SDK ships 122 plots under
   `XCOM 2 SDK/XComGame/Content/XCOM_2/Maps/Plots/` and the module vocabulary is in their own names
   (`ARC_CTY_Blvd_Str_16x08`, `ARC_CTY_Blvd_Crn_16x16`, `ARC_24_Periphery_Commercial`,
   `XComParcelEntrance`), so a plot can be reproduced module for module and the assets chosen afterwards.
   Blocker, measured 2026-11-24: `tools/xcom2/read_umap.py` parses the name table (306 names) and the
   import table, but the SDK package's export table begins at **14800** while the header implies 14916, and
   `read_properties` returns nothing for those exports — so placements are not extracted yet. The reader
   was written for the cooked game packages; it needs a pass for the SDK editor packages.
   Gate: one plot's road and parcel placements extracted, drawn as a plan, and reproduced on a board.

1. **P2 parcel size mix** — 18 / 18×36 / 36×36 m slots, medium dominant (the reference's own mix).
   Gate: ≥2 sizes on a board, none over 36 m.
2. **P4 line of sight as a rule** — walls block, cover absorbs; reject a board with no sightline under
   one weapon range. The generator already reports the metric; the rules do not read it yet.
3. **P3 cover placement by lane/wall edge** rather than kerb rows, low ≥60%.
4. **P5 biome by asset swap** — one layout, three biome skins (the reference's own technique).
5. **Kit gap** — author low-cover pieces per biome; the low share stops at 54% because some kits hold
   almost none.

Authority and detail:

**Track A (in-house generation):**

- [`docs/STYLE_BANDS.md`](docs/STYLE_BANDS.md) — the published bands and where our profiles sit; the
  target is AAA-PC and the dead-end list there is binding.
- [`docs/ASSEMBLY_MODEL.md`](docs/ASSEMBLY_MODEL.md) — how characters are actually built (parts, sockets,
  per-part bakes), what we do instead, and §10/§11 on the texture stage and its VRAM reality.
- [`docs/IMG23D.md`](docs/IMG23D.md) — the shape stage: engines, the spec-sheet multiview route
  (`panel.py`), the per-view rescaling trap, and the measured numbers.
- [`docs/GENERATION_TRAINING_RESEARCH.md`](docs/GENERATION_TRAINING_RESEARCH.md) — what to train and what
  not, the 8 GB / 31 GB envelope, dataset manufacture, and the evaluation gates.
- [`docs/AGENTIC_3D_RESEARCH.md`](docs/AGENTIC_3D_RESEARCH.md) — what agents can and cannot do in Blender,
  the five transferable mechanisms, and the ranked gaps (G1–G8).
- [`docs/3D_ASSETS.md`](docs/3D_ASSETS.md) — the 3D operating manual and the GLB contract.

**Track B (reference corpus):**

- [`docs/ASSET_SPEC.md`](docs/ASSET_SPEC.md) — **the contract**, source-agnostic: what any asset
  must satisfy to work here, every item labelled measured / engine / choice. Read this first.
- [`docs/METHOD_PORTABILITY.md`](docs/METHOD_PORTABILITY.md) — the IP boundary (what we inherit, what
  we replace) and the adapter interface that lets a non-DoW2 source feed the pipeline.
- [`docs/ASSET_SPEC.md`](docs/ASSET_SPEC.md) §11 + `npm run guard:spec` — the enforcement.
- [`docs/DOW2_COMMUNITY_TOOLCHAIN.md`](docs/DOW2_COMMUNITY_TOOLCHAIN.md) — **one implementation of
  that contract**: the community importer, its constants, the pose sequence, the pruning rules, the
  export flags, the traps.
- [`docs/DOW2_ANIMATION_DECODE.md`](docs/DOW2_ANIMATION_DECODE.md) — the clip formats (delta-compressed
  **and** interleaved) and our decoder.
- [`docs/HANDOFF_TURN_BASED.md`](docs/HANDOFF_TURN_BASED.md) — the self-contained handoff prompt.
- [`docs/DOW2_STANCE_REFERENCE.md`](docs/DOW2_STANCE_REFERENCE.md) — how DoW2 units stand and the
  import rules.
- `docs/KNOWN-ISSUES.md` — recorded defects, not masked.

---

## R0. AAA-PC tier — built and gated (2026-11-23)

The pipeline can now produce the published AAA-PC band from an existing generative source, and refuses
to pass unless every gate passes:

```bash
tools/build_unit_aaa.sh line_infantry \
  output/img23d/line_infantry_mv/front.glb \
  output/img23d/line_infantry_mv/atlas/unit_textured.glb iron_directorate
```

Measured on line infantry: **120,000 tris, 1,366 px/m at 4096, 4K baked normal+AO, 22 joints,
9 clips, 4 transferred material slots, 15.3 MB, `glb_contract --kind aaa_pc` PASS, band PASS**.

Authority: [`docs/STYLE_BANDS.md`](docs/STYLE_BANDS.md) (sourced industry bands, our measured
position, and the dead-end list). The fidelity gap was three of ours, not the generator's:
a 4,160-tri profile with `normal_map: false`; bake tools that existed but were never called; and a
`texel_grid` UV layout that cannot carry a PBR normal map. All three are closed.

Open on this tier: a real LOD chain (the profile declares 120K→60K→25K→10K but only LOD0 is built);
per-unit material-slot review (slots transfer by nearest surface, which is correct but unaudited); and
the vision review gate (`tools/review/`) is built but not yet certified — see the T1 entry below.

### Modular assembly — the correction this pipeline needed (2026-11-23)

Research and comparison: [`docs/ASSEMBLY_MODEL.md`](docs/ASSEMBLY_MODEL.md). Short version: modern
characters are **assembled from parts on a shared skeleton with sockets** (Epic: "modular characters
comprised of multiple Skeletal Meshes"; gear attaches to sockets), and our AAA route was building one
fused mesh with one atlas — which is why every material decision was a global compromise.

Now emitted by `tools/build_unit_aaa.sh` alongside the combined LOD0:

```
output/aaa/line_infantry/parts/line_infantry_{armour_primary,metal_trim,armour_secondary,underlayer}.glb
output/aaa/line_infantry/unit.manifest.json   # parts, tris, sockets (Head/RightHand/LeftHand/Spine*/Hips), skeleton
```

Implemented as a pipeline stage (`tools/blender/aaa_assemble.py`, step 2/5), verified by re-loading
every export: `skeleton.glb` with 22 bones, 9 clips and **5 SOCKET_* nodes parented to their joints**
(`SOCKET_weapon_r`→RightHand, `SOCKET_weapon_l`→LeftHand, `SOCKET_head`→Head, `SOCKET_back`→Spine2,
`SOCKET_hips`→Hips); 4 parts at 43,008 / 31,266 / 29,724 / 16,002 tris, each skinned to that rig with
its own LOD1–LOD3 chain (50/25/10 %); `unit.manifest.json` carrying budgets, sockets and provenance.
Re-importing skeleton + parts renders the identical figure, so the set is complete.

**Per-part bakes: done** (step 1 of `docs/ASSEMBLY_MODEL.md` §7.4). Each part now carries its own UV
layout, its own resolution chosen from its own surface area, and its own albedo/normal bakes:
1,339 / 1,053 / 1,081 / 1,691 px/m at 4096/2048/2048/2048 — all above the 1024 px/m floor. The set
still composes to the identical figure.

**Socket-parented rigid gear: done** (step 2 of §7.4). 8 rigid pieces (helmet, boots, thigh/knee/toe
plates, 16,577 faces total) are extracted by a measured rule (all vertices >=0.95 on one bone), parented
to their socket on a 12-socket skeleton, and verified: posing the rig from a clip leaves each piece's
transform in the pose bone's space unchanged (drift 0.0). The body ships with those faces removed
(103,423 faces), so the set is body + gear.

Measured limitation: there is **no rigid cluster at the hands** — the rifle was skinned into the body,
so it is not separable by this rule. That is what step 3 (shipped wargear) exists to fix.

**Albedo route fixed** (§7.3c): library PBR albedo as base with a per-part unit tint, and the body/gear
stage now runs on the per-part set so those materials actually reach the deliverable. The unit reads as
its design for the first time (camo trousers, gold trim, plated armour, detailed rifle).

Remaining gap, stated plainly: the albedo is a composite of a 1K tiling library and a flat tint, **not
an authored 2K-4K albedo set matched to the concept**. That is the last art gap and it needs a real
albedo source, not more compositing.

Projection texturing from the four reference views was attempted and parked (§7.3c): it needs a camera
solve, because an orthographic bbox mapping cannot align a generated mesh to a flat drawing. The shipping
albedo is therefore library PBR x per-part unit tint, which reads as the design (navy plate, camo
trousers, gold trim, detailed rifle) but is soft — it is a composite, not an authored set.

**Vision gate: CERTIFIED** (docs/ASSEMBLY_MODEL.md §8). It separates a good render from a detached-part
render and a flattened one, names the injected defect, and scores the good one higher (7.0 vs 4.0). Its
first certified review found a real bug — part materials had metallic/roughness linked to a texture, so
every authored value was ignored; the exported GLB now carries `armour 0.1/0.55`, `metal_trim 0.55/0.50`,
`underlayer 0.0/0.92`. The gate returns `continue` at 7.0 across all five features.

Albedo: luminance flattening of the library (removes baked lighting, which read as specular) is kept;
per-slot desaturation was measured and **rejected** — it removed the yellow-band defect but also the gold
trim and camo identity. Final authored factors: armour 0.10/0.55, metal_trim 0.55/0.50, underlayer
0.00/0.92, exported as factors with no metallicRoughness texture (verified in the GLB).

**Root cause of the material gap, measured** (`docs/ASSEMBLY_MODEL.md` §10): the competitors run a
dedicated PBR *texture-generation* model; we never do. Ours is wired (`tools/img23d/paint_run.py`,
Hunyuan3D-Paint) and all four dependency blockers are solved, but it **does not fit 8 GB as a single
process** — it OOMs while loading the 2B weights, runs on CPU but then dies in the CUDA-only renderer.
**This is the concrete reason our materials are not at competitor tier.** (Corrected 2026-11-24: the fix
is **granularity**, not a 24 GB card — see A0.1. The stage already runs at 4.48 GiB resident; it fails by
20 MiB at the forward.) Until A1 lands the albedo is a composite of a 1K library and a flat tint.

**Complete-looking assets without the texture model** (§11): shipped authored art is used only where the
slot genuinely matches (Cadian camo on the trousers, IG kit on the webbing) and the plates keep tinted
library albedo, which is solid navy — the concept's actual colour. Putting the camo on the *plates* was the
gate's critical defect; corrected. **The certified gate now returns `continue`, 7.0 across all five
features, with an empty defect list.** The multi-process paint split is **built** (`tools/img23d/paint_split.py`, §11b): stage 1 (renderer)
**works** and produced 6 normal + 6 position maps. Stage 2 (diffusion) was recorded on 2026-11-24 as
**6.38 GiB needed against ~6.2 GiB available**, and re-measured the same day after the dino-on-CPU patch
as **4.48 GiB resident, 5.80–6.59 GiB at the forward, OOM by 20 MiB** — the failure moved from the load
to the forward, and view slicing (3 and 4 views) did not move it. Six faults were fixed to get this far
(PIL control maps, channel-last map resampling, mesh_utils import, and three offload API failures).
**A1 is the unblock, and it is streaming, not hardware.**

The gate's remaining defects are now **source geometry, not material**: bulbous helmet, thin groin plate,
stockier proportions. Those come from the generated mesh and cannot be fixed downstream — they need better
source geometry. Open beyond that: an authored albedo set (compositing cannot close it); parts
authored/sourced separately (step 3), which also fixes weapon separability; P3-SAM for units with no
shipped gear (step 4).

## R1. Two tracks

**Track A — in-house generation (the product).** Geometry, materials, rig and clips produced here from our
own concept art, at the AAA-PC band, IP-clean. Programme and gates: the Track A sections above. This is
where the work goes; nothing in Track B is a prerequisite for it.

**Track B — the reference corpus (the yardstick).** DoW2 units and XCOM2 map pieces copied 1:1, measured,
and scored — used as the quality benchmark, the calibration corpus for A6, and the playable fallback while
Track A catches up. For DoW2 the deliverable is its **action library** (it is an RTS, so its locomotion
cycles are not the point); for XCOM2 it is the plot/kit grammar. Track B output is not shipped as our art.

### The correction that decides the rest of this document

Until 2026-11-24 this file said the 24 GB card was the unlock for the texture stage. That was wrong, and
the measurement that disproves it is in A0.1: the stage runs at 4.48 GiB resident on a card with 6.3 GiB
free and fails a 20 MiB allocation, while its largest single streamable tensor is 56.2 MiB. We were
holding the model whole and shrinking the work; the ecosystem holds the work and streams the model. That is
the whole of A1, and it costs time, which is the resource we have.

## R2. State, measured (2026-11-18, session 2)

| piece | state | evidence |
|---|---|---|
| assembly | **working, community toolchain, table-driven** | `tools/dow2/build_community_units.py` builds all seven units from a table of shipped files; damage states and extra LoDs are pruned per part |
| rig | **working** | the add-on builds the armature from the model's own `FOLDSKEL` with its bone-axis adapter |
| clips | **working, both formats** | delta-compressed **and** `hkInterleavedSkeletalAnimation` (151 of 182 interleaved clips validate against their own reference pose; the 31 others are partial-track clips) |
| heads | **working** | from the ebps `animator_attachments`, chapter variants skipped |
| weapons | **working for all seven** | each unit's `default_wargear` resolved to shipped models: guardsman lasgun, necron tachyon arrow, tau plasma rifle, chaos power sword + bolt pistol, eldar witchblade + shuriken pistol, warboss kustom shoota + huge choppa, lictor talons (part of its armour) |
| materials | **working, opaque** | every unit material exports `OPAQUE` + single-sided (the add-on's alpha wiring made every material `BLEND`, which is why units were see-through and lost parts at an angle); `dow2_alphaTest` honoured as MASK where a source declares a cutout |
| action coverage | **7–21 actions per unit** | see the scorecard below; the four aim directions are new, and the Tau's aim set is static by design (its stance clip is two identical frames) |
| layering | **aim directions baked, fire/idle layers not** | the shipped single-track upper-body layers are composed onto the stance for `aim_left`/`aim_right`/`aim_up`/`aim_down` (5 units; the necron uses its shipped aim-pivot clips). The `.hkanim` is a clip container (227 embedded packfiles), so the state machine's *other* layer uses (fire over run, idle additive) are still exported as base clips |
| lab page | **45 units live** | `fidelity.json` regenerated (45 units, 542 actions, 0 FAIL), `UNIT_ASSET_REV 20261153`, dist rebuilt byte-identical to `public/` |
| masters conversion | **complete — 52 of 52 master entries dropped** | `tools/dow2/roster.json` (45 units) → `dow2Roster.ts` → `UNIT_MODELS` serves every archetype from a converted unit and drops the authored masters; the tab is now `ROSTER · converted` |
| playback speed | **1:1 with the shipped clip** | every action baked at its own duration on one 30 fps timeline; measured 0.000x deviation across 132 actions (`action_motion --timing-only`) |

### Per-unit scorecard

Rubric (110 points): assembly 20 · rig/weights 20 · materials 15 · weapons 15 · action coverage 20
(resolved/20, capped) · visual gate 10 · layered animation 10 (5 = aim directions composed from the
shipped layers, 3 = shipped aim-pivot clips only, 0 = no composition). A component is only scored when
it is measured — the visual gate means the renders were read against `docs/evidence/dow2-stance/`.

| unit | assembly | rig | materials | weapons | actions | visual | layering | total |
|---|---|---|---|---|---|---|---|---|
| dow_ig_guardsman | 20 | 20 | 15 | 15 | 20 | 10 | 5 | **95 %** |
| dow_eldar_farseer | 20 | 20 | 15 | 15 | 18 | 10 | 5 | **94 %** |
| dow_ork_warboss | 20 | 20 | 15 | 15 | 18 | 10 | 5 | **94 %** |
| dow_chaos_sorcerer | 20 | 20 | 15 | 15 | 17 | 10 | 5 | **93 %** |
| dow_tau_battlesuit | 20 | 20 | 15 | 15 | 15 | 10 | 5 | **91 %** |
| dow_tyranid_lictor | 20 | 20 | 15 | 15 | 13 | 10 | 5 | **89 %** |
| dow_necron_overlord | 20 | 20 | 15 | 15 | 11 | 10 | 3 | **85 %** |
| dow_tau_gun_drone | 20 | 20 | 15 | 15 | 7 | 10 | 5 | **84 %** |
| dow_tau_marker_drone | 20 | 20 | 15 | 15 | 7 | 10 | 5 | **84 %** |
| dow_tau_shield_drone | 20 | 20 | 15 | 15 | 5 | 10 | 5 | **82 %** |

Action coverage per unit (of the 20-name action set plus the four aim directions; missing names are
loadouts that ship no clip for them, which the manifest records as `not shipped`):

- guardsman 21 — 17 named actions + 4 aim directions; missing ability, leap, death_sync
- eldar 18 — missing idle_crouch, reload, ability, thrown_getup, death_sync, pinned
- warboss 18 — missing idle_crouch, reload, ability, leap, death_sync, pinned
- chaos 17 — missing idle_combat, idle_crouch, reload, grenade, leap, death_sync, pinned
- tau 15 — missing idle_combat, idle_crouch, reload, melee_01..03, ability, death_sync, pinned
- lictor 13 — missing idle_combat, aim, fire, reload, grenade, death_sync, pinned (a melee creature:
  its loadout ships no ranged clips, so it has no aim layers either)
- necron 11 — missing idle_combat, idle_crouch, reload, melee_03, grenade, ability, hit, thrown_getup,
  leap, death_sync, pinned
- tau_gun_drone 7 / tau_marker_drone 7 — turret rigs whose loadouts ship 12 clips each (`dhg_*`/`dm_*`):
  idle, fire, move, two deaths and two aim layers. No aim stance clip (the layers rotate the gun mount
  onto the idle), no melee, no reload, no crouch
- tau_shield_drone 5 — idle, ability (`sd_ability_field`), death, move. It ships no fire clip: its
  loadout is a support field

The gap to 100 % is the same two things for every unit: the game's layered animation (10 points) and
the actions their loadout genuinely does not ship.

## 2b. Roster conversion (the masters tab)

The masters tab lists `UNIT_MODELS`; the DoW2 roster is prepended to it and a master is dropped
automatically once every archetype it serves is covered (`stillNeeded` in `unitModels.ts`). Measured
now: **all 52 master entries are dropped** — every archetype is served by a converted unit, and the
authored masters are gone from the roster view. The tab is relabelled `ROSTER · converted`.

Coverage per faction (45 units): iron_directorate 9, cinderborn 9, eldar 5, ork 6, tyranid 6, tau 4,
necron 2. Where the shipped data offers fewer units than roles (Necron: 2 units for 4 roles; Tau: 4 for
6), one converted unit covers several archetypes — that is what the game itself does, and it is
recorded in `tools/dow2/roster.json` rather than invented.

Converting one is: add a row to `tools/dow2/roster.json` (ebps stem, faction, archetypes, optional
body/head overrides), run `discover_units.py --emit-build-specs` + `--emit-catalogue`, build with
`build_community_units.py --specs`, then the render gate. Data traps already paid for: several units'
own `.model` is a skeleton stub with no geometry (the body is the wargear armour — the ogryn, the
Zoanthropes and the Great Unclean One have *neither*, so they are skipped); some loadouts name clips
without the `fb_` prefix; vehicle rigs have no hand bones and name their clips `idle`/`drive`/
`death_die`; and a clip can ship for a unit without animating it (the Chimera's `fire_banewolf` drives
the Banewolf's turret — the action library now rejects a static candidate when a moving one exists).

## 2b2. Method capture and the portable spec (session 9, P0) — DONE

The pipeline was bootstrapped by reverse engineering DoW2, and the docs recorded *what we did with
DoW2* rather than *the method itself*. That is now fixed, because the art must eventually be ours.

- **`docs/ASSET_SPEC.md`** — the source-agnostic contract: space/scale, mesh (attribute set, 4
  influences/vertex, LODs, bounding volumes), rig, animation (per-frame local transforms, quaternion
  continuity, duration formula), material (the 28-slot interface and the specular-RGB/gloss-A
  convention with its exact metalness/roughness arithmetic), collision/physics/cover, terrain (8
  layers, 2 RGBA weight masks, activity grid, normalised blend), map format. Every item is labelled
  **measured** / **engine** / **choice**, with the file and line that settles it.
- **`docs/asset_spec.json`** — the machine-readable form, and **`tools/spec/validate_assets.py`**
  (exposed as `npm run guard:spec`) which checks our assets against it and cross-checks the spec
  against `tools/glb_contract.py`'s limits so prose, spec and gate cannot drift.
- **`docs/METHOD_PORTABILITY.md`** — the IP boundary with a primary source (US Copyright Office
  Circular 31, 17 U.S.C. §102(b): methods and systems are not protected; expression is), the
  inherit/replace lists, and the adapter interface a non-DoW2 source must satisfy.
- **Spec §9, "whose limit is it"** — 4 influences/vertex is a vertex-format fact (enforced); DoW2's
  54 bones per mesh is a D3D9 constant budget (recorded, **not** enforced: 19 converted units exceed
  it, up to 110 joints, and render correctly under our 256-bone WebGL2 limit).
- Measured state: `guard:spec` PASS over `env=151, prop=38, tile=1, unit=200, weapon=8`, with 28
  flat-colour imports recorded (shipped weapon shells and two necron units ship no texture, so no UV
  set exists to carry) and 19 units over the source engine's bone limit.
- Gate change: a `weapon` class was added to `tools/glb_contract.py` and to `scripts/guard_glb.py`'s
  path mapping (a standalone weapon has no armature of its own — it parents to a hand bone), keeping
  `guard:glb` at 246 checked / 0 failing.

Still to adopt from the community package (recorded, not started): the `.simbox` physics hulls, the
`.collision` simple/complex generators, `.markers`, `.hkanim` additive layering and `.motiontree`
state machines. Terrain layer blending is **done** on both surfaces: the forge and the game render
the eight-layer blend from the decoded masks (`docs/ASSET_SPEC.md` §7).

## 2c0. Map import into the forge (session 9, P1) — DONE

`tools/dow2/forge_import.py` converts a decoded shipped map into a forge layout (relief, biome,
placements) and six maps ship under
`Imperium-of-Ash/frontend/public/assets/maps/shipped/`. Three bugs were measured and fixed:

- **relief was carried at source scale**: 172-309 steps (60-108 m) on a 24x20 board of 2 m cells, so
  the camera sat inside the hillside. The board's relief is now normalised to a **6-step (2.1 m)**
  budget with the true source range kept in `source.relief`; a test asserts no imported layout
  exceeds it.
- **vista pieces were placed as board props**: `rock_pile_long_01` is 17 x 11.8 x 26.9 m and landed
  as a monolith in the middle of the board. `vista_*` entries are now excluded from placement, and a
  test asserts it.
- **the camera did not fit the board**: `span * 0.62 + 5` put a 48 m board outside a 45-degree frame.
  Framing now fits the board's diagonal to the camera's horizontal field of view and lifts the target
  to mid-relief.

Tests: `mapLayout.test.ts` 14 passing, including relief round-trip, resize/crop behaviour (the board
has a 4x4 floor), malformed height rows, and every shipped import inside the board, inside the kit,
non-vista, with relief within budget.

## 2c1. Map import quality and passability (session 9, P2) — DONE

- **The nav grid is decoded**: `WRLD/WLDI/PFDR/PRMP` layer 0 is width x height passability bytes
  (measured on `xp2_a_chapterkeepselenon`: 93,168 of 163,840 cells are zero, i.e. blocked). Imports
  now paint `impassable` where the majority of the nav cells under a board cell are zero, so an
  imported map carries its real walkable shape (61-174 painted cells per board).
- **The prop mapping is exact-then-head-noun, not prefix.** The old longest-shared-prefix rule is why
  a desert map placed `desert_mussel` 38 times. Resolution is now printed per map and recorded in
  `source.placement_resolution` with the top unresolved names: 47-74% of placements resolve.
- **The kit was rebuilt to 185 props (172 board, 13 vista)** from the corpus by frequency and scale
  (`--min-placements 25 --max-size 10`), up from 109. Exact coverage of corpus placements rose from
  30% to 51%. Two selection bugs were fixed: a blueprint's name is not its model's file name
  (`lab_wall_02a` ships as `sh_labwall_02a.model`, the most-placed wall in the corpus), and a flat
  `max(dimension)` test rejected a 12 m wall for being long while accepting a 7 m boulder.
- **Props with no diffuse map** in the source carry a `tint` measured from their biome's ground
  colour, and the forge applies it; the forge's lighting was also re-balanced (exposure 1.5 -> 1.0,
  total illumination ~6x -> daylight) because pale albedo clipped to white.
- **The forge paints relief**: `raise`/`lower` brushes at `ELEVATION_STEP`, clamped to
  `MAX_RELIEF_STEPS` (6), and `layoutToHeightGrid` exports it. Paint overlays follow the terrain.
- **A flaky test was fixed at the source**: `demoBackend.test.ts` failed 1 run in 3 because the demo
  shapes its board from an unseeded `Math.random`. `setDemoRandom` now lets a test fix the board;
  682 tests pass, repeatedly.

## 2c2. Composition model (session 9, P5) — DONE

The board is now authorable against a measurement instead of a taste. `tools/dow2/composition_model.py`
measures the corpus (57 maps, 2,861 placements, 225 board windows) and `docs/MAP_COMPOSITION.md`
records the grammar. The parameters an author builds to:

- a board is a **1:1 window** (48x40 m for 24x20 cells), never a squashed map;
- **~26 props** on a 24x20 board (1.13 per 100 m2), **~74** on 40x40;
- prop spacing **~3.94 m** in runs, clumping index **1.30** (a uniform scatter measures 0.94);
- **35% of props embedded in blocked geometry**; lanes **18 m** wide; landmarks every **~37 m** and
  cover deliberately *not* heaped around them (87% of props are >20 m from the nearest objective);
- decals at **0.21 per 100 m2** (~13 per board) — the layer we do not render yet.

Two findings were falsified and recorded: props are *not* gathered into pockets (single-linkage at
3-20 m gives singleton clusters; the clumping is 1.30 on a dispersion index), and **density does not
separate an authored board from a random scatter** — arrangement does (clumping 1.31 vs 0.94, spacing
3.86 vs 4.42 m). A rule that only fixes prop *count* still looks random.

`tools/dow2/test_composition_model.py` is the acceptance test and passes: it fails if shipped windows
stop being more clumped and more tightly spaced than a uniform scatter, or if a parameter vanishes.

Consequence fixed in the import: `forge_import.py` now windows at 1:1 instead of squashing the map
onto the board. Imported boards went from 172 props to 7-22, which is the corpus band — the old
figure was a 6.6x overdensity.

## 2c3. Decal layer (session 9, P6 step 1) — DONE

The painted ground is decoded and rendered. `SCEN/GEWD/TERR/TTEX/COMP/RCSP/SPLT` holds one record per
decal: `u32 id, u32 name_len, name, f32 x, z, size_x, size_z, rotation` — measured across the corpus
as **420 distinct decals over 19,930 placements** (349 per map, sizes 1.3-70 m).

- `tools/dow2/decal_kit.py` resolves each decal name to its shipped texture
  (`nm_snow/snow_slab_01` -> `terrain_textures/splats/nm_snow/snow_slab_01_dif.dds`) and exports 420
  textures with the corpus usage count to `frontend/public/assets/decals/` (74 MB).
- `forge_import.py` carries the decals inside a board window into the layout (`decals` array, float
  cell coordinates, metres, radians).
- The forge renders them at their authored position, size and rotation, with a `decals` toggle, and
  the layout format round-trips them (18 mapLayout tests, including footprint-based removal and
  crop-on-resize).

## 2c4. Landmark layer (session 9, P6 step 2) — DONE

The maps' functional identity is imported: capture points, requisition points, resource drops,
generators, stratagem drops. 36 distinct gameplay blueprints exist across the corpus and they are
named by function, not by mesh — `victory_point_pvp` is drawn with `victory_point_02`,
`strategic_point_pvp` with the `capture_point` beacon. `forge_import.py` carries that mapping
explicitly and skips invisible helpers (blockers, spawns, `*_proxy` meshes), because rendering a proxy
puts a box where nothing should be.

- 16 visible gameplay markers built into the kit (gameplay group).
- Import resolution rose to **74-90% of placements per map** (from 47-74%).
- The kit is now 417 props (every board-scale prop the corpus uses, 84% placement coverage) at
  363 MB, and `guard:glb` checks 544 files at 0 failing.

## 2c5. Ground blending (session 9, P6 step 3) — DONE

The terrain now renders as the shipped maps build it: **eight layers blended by two RGBA masks**
(layer `i` weight = `mask[i // 4]` channel `i % 4`, `sum(w_i * layer_i) / sum(w_i)`). The masks are raw
RGBA at map resolution, decoded from `RCTI/MASK` (512x512 on a 1v1 map, 800x800 on a large one).

- `tools/dow2/terrain_bundle.py` writes per map: 8 layer textures, 2 masks, and a manifest.
- `forge_import.py` attaches the bundle to the layout; the forge renders it with
  `frontend/src/three/terrainBlend.ts`.
- Measured on the six shipped layouts: 7-8 layers and both masks each; 16 MB of textures.

Two traps paid for: GLSL ES 1.0 cannot index a sampler array with a loop variable (the eight samples
are unrolled), and the shader's lighting had to be matched to the forge's rig or the terrain renders
as a dark slab with lit props on it.

## 2c6. Vista (session 9, P6 step 4) — DONE, with a measured caveat

The shipped vista models are in the kit and a placed vista piece imports and renders (verified on
`6p_angelgate`, whose three 60 m drain pipes now draw on the board). Two things were measured and
recorded rather than assumed:

- `counts.vista_objects` (469/map, 1026 on hive city) is **a reference count, not a placement count**:
  each `VIZO` under `SCEN/MEAD/MOM!/OBJS` is a `DATAOREF` reference to an object defined elsewhere.
- Only **3 distinct vista blueprints** are actually placed across the 57 maps
  (`smokestack_large_02` x8, `long_flags_01` x3, `pipe_drain_large_01` x1), because DoW2's horizon is
  largely baked into the terrain and skybox.
- `forge_import.py --centre x,z` puts a board window over any feature, which is how a vista-heavy
  board is produced; `--only`/`--centre` runs now merge into the shipped index instead of replacing
  it.
- The camera frames props' own extents: a 60 m drain pipe on a 48 m board previously put the camera
  inside the scenery.

## 2c7. Board grammar (session 9, P7) — DONE

The RNG scatter is gone. `frontend/src/three/boardGrammar.ts` generates a board from the measured
parameters: lanes first, building plots with alleys, cover 60% in runs along the buildings and 40%
spread in the open at the measured spacing, a minority embedded in the blocked mass, one landmark, and
decals on the lanes. It measures its own clumping and repairs it into the corpus band (0.85-2.1),
because the block layout alone swung from 0.4 to 3.7.

Certified with `tools/dow2/score_generated.py`, which scores generated boards with the same
`score_board` the corpus model uses. Measured over 12 boards at 24x20: density 1.15/100 m2 (corpus
1.13), **mean deviation 0.25** (shipped windows 0.65, uniform scatter 0.55), clumping **1.45**
(corpus 1.30, scatter 0.94).

Replaced: the cell-wise `Math.random()` pass in `addRandomCover` (used by the urban, jungle and desert
battlefield generators) and the second random pass in `defaultScenario.ts`. The forge gains a
`generate` button and a board-size control.

Two failures found and fixed, both recorded: the first version piled every prop on the perimeter of
one big block, and the scorer compared cell coordinates against a model measured in metres (reporting
dispersion 3.7 for boards already repaired to 1.45).

## 2c8. Staged layout library (session 9, P8) — DONE

68 staged layouts: 32 map variants (8 shipped windows x 4 seeds, cover re-laid on the imported ground)
and 36 biome boards (12 biomes x 3 seeds). `frontend/scripts/stageLayouts.ts` builds them,
`public/assets/maps/catalogue.json` carries the metadata and measurements, and the forge's `staged`
browser lists them so the library can be walked and judged.

Measured: density 0.99-1.15 per 100 m2 (corpus 0.41-1.31), clumping 0.90-2.08 (corpus 0.81-2.14),
embedded share 0.14-0.45 (corpus 0.35); scored against the corpus model, mean deviation 0.30 over 68
boards with clumping median 1.45.

`stagedLayouts.test.ts` guards it: every entry has a file, every prop is in the kit and inside the
board, every entry is in band, every window offers several distinct fights, and a map variant keeps
its imported ground.

Also this session: the vehicle-husk gap was closed (16 husks built, 270 of 273 corpus husk placements
covered) and `model_for` now resolves a blueprint's model from its own `animator` line rather than
guessing from names.

## 2c9. Staged layouts in the game (session 9, P9) — DONE

The library is playable, which is the only way to judge a generated board as a game rather than as a
plan.

- `Imperium-of-Ash/frontend/src/data/demoLayout.ts` holds the active layout; `buildDemoBattle` builds
  the grid from it (`layoutToTerrainGrid`), places its props as dressing, takes the board size from
  the layout and places both forces on passable ground. Without a staged layout the board is the
  product model's 23x23; the hardcoded 23/21 bounds are now board-derived.
- `/layouts` lists the catalogue (68 boards with density, clumping, embedded share) with kind and
  biome filters and a play button per row.
- `demoLayout.test.ts` (5 tests): board size, blocked ground, props as dressing, unit placement on
  passable cells, and the 23x23 fallback.

Recorded: the offline demo still shows the global server-status overlay when no Go backend is
running. That is pre-existing and unrelated to the layout path — the board renders behind it.

## 2c10. Real-world scale and weight-correct roster (session 9, P10) — DONE

- **Scale**: the shipped models are not in metres and their ratios differ per model (guardsman
  2.97 m, Chimera 6.96 m, Baneblade 10.55 m against 1.85 / 3.7 / 5.3). `build_community_units.py`
  now carries a real-world height per unit and the importer scales the rig to it before export, so
  the correction is baked into geometry and skeleton together. All 45 units rebuilt: guardsman
  1.96 m, Chimera 3.70, Sentinel 4.47, Manticore 4.00, Baneblade 5.30.
- **Roster**: the archetype mapping was positional, so a Baneblade held `logistics_engineer` and a
  Sentinel `pathfinder_scouts` — a scout squad rendered as a walker. Each heavy/vehicle model now
  carries a unique weight-class archetype and no infantry model carries one.
- `UNIT_ASSET_REV` bumped so clients reload the rebuilt models.

**A mission now reads the catalogue.** `backend/internal/stagedboard` loads the staged catalogue, picks
the board for the mission's biome (hashed from the mission id), derives the authoritative cells (paint ->
terrain, relief -> elevation, props -> cover tiers from the shipped cover volumes), places both sides in
the board's landing zones, and publishes `board_surface` / `board_light` / `decals` / `rooms` on the
battle state. Verified live on `m-pve-urban-1`: board `6p_angelgate_v2202`, 24x20, 183 impassable / 237
open / 60 cover, and the client drew the map's own ground mesh and the baked light. The generated parcel
grid is now the fallback for a biome with no staged board, not the default.

Recorded, not done: the `VIZO` reference graph is decoded as references but not resolved.

The board now draws what the pipeline decodes: the map's eight-layer ground at the board's window
origin, its painted decals, and building faces from the shipped wall kit at 1:1 scale
(`frontend/src/three/boardGround.ts`, `decalLayer.ts`, `structureShells.ts`).

## 2c. Environment kit and the map forge (session 8)

The map-making half of the programme. Measured inventory of what the extraction offers, and what was
built from it:

| piece | state | numbers |
|---|---|---|
| ground materials | **indexed** | `tools/dow2/ground_library.py` → `output/source_lab/ground_library.json`: 1,324 shipped terrain materials (3,519 splats, 1,041 tiles, 537 reflection cubemaps, 23 grass sets) indexed by biome with measured mean colours; 1,216 diffuse maps converted to PNG |
| map corpus | **decoded** | `tools/dow2/scenario_decode.py`: 156 of 164 shipped `.scenario` maps → per-map JSON (entity placements with position, terrain chunks, splats, vista objects) and `output/source_lab/biome_palette.json` (per-biome prop frequency) |
| environment kit | **78 props built** | `tools/dow2/build_env_kit.py` + `tools/blender/dow2_env_import.py`: the props the shipped maps place most per biome, filtered to combat-board scale (≤8 m, ≥8 tris), each with its shipped `.coverbox` volume and measured footprint; GLBs under `Imperium-of-Ash/frontend/public/assets/models/env/` |
| map forge page | **live at `/maps`** | `pages/MapForgePage.tsx` + `three/mapLayout.ts`: the engine grid (2 m tiles, 0.35 m elevation steps), prop palette by biome, cover brush, rotate/raise/remove, save/load JSON, two hand-authored example layouts |

Why the page exists: IoA's battlefield generation scatters cover with `Math.random()`
(`data/scenarios/defaultScenario.ts`), so a layout cannot be judged as a place. The forge places every
prop by hand on the same grid the combat engine uses, shows the shipped cover volume for each prop, and
serialises to a layout a mission can load.

The scenario decoder now follows the community add-on's own map structure (heightmaps, 8 ground layer
pairs, 2 blend masks, per-chunk layer usage, the nav grid, blueprint-accurate placements — see
`docs/DOW2_COMMUNITY_TOOLCHAIN.md`), and the ground palette is built from the maps' layer records.

Still open on this front: structures are not in the kit yet (they are models with motiontrees —
destructible), the big vista props (cliffs, 29 m trees) are excluded by the size filter and want a
separate vista layer, and the ground library's PNGs are indexed but not yet wired into a terrain
material.

## 2c11. Prefab programme (session 10) — RESEARCHED, NOT STARTED

The map work has been dressing a structure that has no parcels. This is the programme that builds the
parcels, and it is written up with sources and gates in
[`docs/PREFAB_PIPELINE.md`](docs/PREFAB_PIPELINE.md). Research findings that decide it:

* **Texture resolution is not the ceiling.** XCOM's own spec authors props at 1024 and ships them at
  512 (`XCOM2Mods_Environments.pdf`); DoW2 ships 256–512. The gap is a **master material with channel
  packing** (spec/cavity/tint/emissive), which DoW2 already ships as `_spc`/`_ocl`. We currently
  collapse four maps into two and pin roughness constant, so every prop shares one response — that is
  the measured cause of "the pieces don't sit together".
* **XCOM's parcel contract is documented and short**: fixed sizes on a 1.5 m tile, asset archetypes
  (never raw meshes), building/floor volumes at 4 m per floor, visibility markup with a build pass,
  group spawns 3x3, spawn restrictors, turret selectors, and a parcel definition with zone, facing and
  entrance flags. Plus two helper maps (a pathing check map and a light environment) that make the
  authoring testable without loading the game.
* **Kit rules are multiples and snaps**: footprints must be multiples of each other, snap at half the
  footprint (Skyrim GDC 2013). Our grid is 2 m, so families snap at 1 m and segment lengths are
  multiples of 2 m.

Phases, each with a gate that can fail (detail in the doc): P0 material spine, P1 kit classification,
P2 prefab schema + validator + check-map overlay, P3 prefab library v1, P4 streets/periphery, P5 detail
layer (decals, light presets), P6 catalogue + solver integration, P7 faction plinths.

State: **nothing implemented yet**. Existing pieces that this builds on: `cut_parcels.py` and
`assemble_parcels.py` (verified 60/60 boards, 0.1 s each), `env_kit.json` (435 props with measured
sizes and cover boxes), `terrain_bundle.py` (ground blending), `decal_kit.py` (420 decals),
`boardLight.ts` (baked light rig), `structureShells.ts` + `buildingPrefabs.ts` (the current shells,
which P1 replaces).

## R3. Ordered next work

The order is the order. Track A first; Track B runs alongside it and never blocks it.

**Now (Track A, in this sequence):**

1. **A1.2 — mmgp on the diffuse pass.** Nothing else in Track A can produce a textured asset until the
texture stage runs on this card, and it is one integration against a known-good reference. Expected first
run: 15–40 min per asset. Gate: peak ≤5.5 GiB and albedo views written. If mmgp fights the custom
pipeline, go straight to A1.3 (block swap) rather than spending a session on API fights — the fallback is
bounded and its numbers are measured.
2. **A1.5 — the A/B that settles A0.1.** One streamed run and one whole-resident run at the same seed,
judged by the vision gate. Record the verdict in this file whichever way it goes; if streaming is not
lossless here, the hardware plan changes and we need to know before spending weeks on A1.3.
3. **A1.6 + A3.2 — painted, per-part output.** The bake pass on streamed views, per part, at the texel
floor. Gate: `aaa_pc` PASS and vision gate ≥7.0.
4. **A2 — the projection albedo**, in parallel with 1–3, because it needs no GPU and closes the art gap
without waiting for A1.
5. **A4 — candidate sets** once A1 is stable, because selection multiplies whatever quality the generator
reaches and it is pure time.
6. **A5 — rig and clips**: the last borrowed class, and the one that makes a unit unambiguously ours.
7. **A6 — the training loop**, when the corpus from A6.1 exists (it is manufactured from configs, so it
can start any time and is a good overnight job).
8. **A7 — the milestone**: seven Phase-One roles in-house at or above their imports, live in test mode.

**Alongside (Track B, each with its gate, none of it blocking A):**

0. **The prefab programme** (§2c11): P0 material spine first, then P1 kit classification. P0 is a
   re-export through a new master material and changes every later render; P1 decides which shipped
   pieces are architecture. Do not start P3 (prefab library) before P0 lands, or its verdict will be
   about materials rather than composition.
1. **The rest of the layering**: the aim directions are composed from the shipped layers now, but the
   game also layers fire over locomotion (`ub_fire_run*` over `fb_run`) and adds idle sway. Those are
   still exported as base clips. The layers and their bindings are decoded; what is missing is the
   *rule* that says which layer applies in which state, which lives in the `.motiontree` state
   machine (we read it only for event timing today).
2. **More units**: the whole Tau drone family is in (gun, marker, shield); next are other factions'
   loadouts, all through the same table (`tools/dow2/build_community_units.py`) — a drone needed only
   a table row plus its clip stems in the action library.
3. **More actions per loadout where the game ships them**: the necron (9) and tau (11) are the thin
   ones; their loadouts ship fewer clips, so this is a unit-choice question rather than a decoder gap.
4. **Ground contact per action**: measure and, where a turn-based consumer needs it, normalise the
   root height per clip. Deaths, getups and leaps legitimately go below the origin (measured: lictor
   leap 1.34 m, guardsman getup 1.42 m) because the shipped clip carries the fall.

**Deliberately not now:** the 24 GB card (A0.1), shape-model training (A8), quantisation-first (A8), and
any work whose gate is "it ran without error".

## R4. Testing — the gate is visual

The numeric gate measures deformation from each mesh's own bind; it passed shard piles. The gate that
catches a wrong bind, a missing part or a broken animation is **looking at renders**.

```bash
# per unit: idle, fire, walk, death, and a close-up of the head and the weapon
blender -b -P tools/render_lab.py -- <lab dir> <png dir> --unit=<id> \
  idle:1 idle:60 fire:30 fire:45 walk:10 walk:20 run:10 run:20 melee:10 melee:30 death:30 death:60 \
  idle:1:head idle:1:weapon
python3 tools/dow2/action_motion.py --lab <lab dir> --static-only
python3 tools/dow2/action_motion.py --lab <lab dir> --timing-only   # playback speed vs the shipped clip
python3 tools/rig_fidelity.py <unit.glb> --clip <action> --frame <n>
python3 tools/lab_fidelity.py --lab <lab dir>
```

Required review for every build:
1. render each unit's idle, fire, walk and death at two frames each, plus a head close-up and a weapon
   close-up;
2. **read the PNGs** and compare against `docs/evidence/dow2-stance/` — a pose that disagrees with the
   shipped game passes every numeric gate and is still wrong;
3. flag any action whose bone motion is below 2 cm (static), and any action whose motion exceeds the
   body height (usually a fall or a leap, not an explosion);
4. record the verdict in this file, not just in the report.

## R5. Commands

**Track A (in-house generation, 8 GB):**

```bash
# THE chain: generated sheet -> orthographic views -> master mesh (proven 2026-11-24)
tools/sheet_to_mesh.sh "$HOME/Downloads/gemini/HQ IOA/<faction>/<faction>__<unit>__01.png" <unit-id>
tools/img23d/split_sheet.py sheet.png --out DIR --order front,right,back,hero   # the step inside it

# review render — the only review entry point (docs/RENDER_PROTOCOL.md)
tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \
    --glb output/sheets/<unit>/front.glb --out output/sheets/<unit>/review

# hand-cut panels, when a sheet is a family sheet or the splitter refuses it
tools/img23d/panel.py sheet.png --out /tmp/views --box front:X,Y,W,H --box side:X,Y,W,H --mirror left=side

# texture stage, split into processes (stage 1 works; stage 2 is A1)
PAINT_DEVICE=cuda tools/img23d/.venv/bin/python tools/img23d/paint_split.py all \
  --mesh output/img23d/<unit>_mv/lod0_uv.glb --image output/img23d/<unit>_mv/front.png \
  --work output/aaa/paint --out output/aaa/paint/<unit>_painted.glb \
  --res 512 --render 1024 --texture 2048 --views 6

# AAA-PC assembly, gated end to end
tools/build_unit_aaa.sh <unit-id> <high-poly.glb> <reference-rigged.glb> <faction>
python3 tools/glb_contract.py output/aaa/<unit-id>/<unit-id>.glb --kind aaa_pc
```

**Track B (reference corpus):**

```bash
export DOW2_RETRIB=<unpacked DoW2 data>    # needs sga_art/ and attrib-decoded/
python3 tools/dow2/build_community_units.py --list
python3 tools/dow2/build_community_units.py --only dow_ig_guardsman
python3 tools/dow2/build_community_units.py
```

## R7. Render — what is protocolised and what is not

**Protocol: `docs/RENDER_PROTOCOL.md`.** It is the single page for render commands, verified environment
traps and measured costs. Do not write another preview script.

| need | entry point | state | measured |
|---|---|---|---|
| judge a mesh (form, silhouette) | `tools/blender/render_review.py` (via `blender_run.sh --job render`) | **works, protocolised** | 4 views 1.0 s, 3 s wall |
| judge materials on a mesh | same, `--material`; or `preview_unit_materials.py` | **works** | seconds |
| visual-gate ortho proof | `tools/blender/ortho_proof.py` | **works** | seconds |
| 8-direction sprite masters | `master_render.py` (+ `RENDERING_STANDARDS.md`) | **works**, sprite tier only | ~5/22/43 s per frame by quality |
| normal / AO bake | `aaa_bake.py`, `bake_normal_maps.py`, `bake_ao_maps.py` | **works** | 5.4 s / 9.3 s at 4K |
| VRAM gating + job profiles | `tools/blender_run.sh`, `tools/gpu_policy.py` | **works** | render 2200 MB, bake 3600 MB, shape 5600 MB |
| in-engine footage | test mode, `localhost:8080` | **works** | — |

**Not covered by the protocol, stated plainly:** there is no *automated* pass/fail on a render — the review
is eyes plus the vision gate (`tools/review/`); and no render is a verdict on quality by itself (R4).

## R8. Asset map — every work item, its state, and the evidence

Legend: **WORKS** = verified on this box · **PARTIAL** = some of it runs, the rest is blocked or unbuilt ·
**BLOCKED** = waits on a named thing · **NOT STARTED** = nothing built yet · **DECIDE** = needs the owner.

| work item | state | evidence / blocker |
|---|---|---|
| shape generation (2mv / 2mini) at 8 GB | **WORKS** | 4.5 GiB peak, 96–158 s, octree 384, watertight outputs |
| generated sheet → orthographic views | **WORKS** | `split_sheet.py`, 4 figures detected, panels 264x471 |
| sheet → master mesh | **WORKS** | 163 492 verts, watertight, 158.6 s (line infantry) |
| review render | **WORKS** | `render_review.py`, 4 views in 1.0 s, `RENDER_PROTOCOL.md` |
| texture stage: render pass | **WORKS** | 11 s, 6 normal + 6 position maps |
| texture stage: diffusion pass | **BLOCKED** | OOM by 20 MiB at the forward; A1 (mmgp / block swap) unbuilt |
| texture stage: bake pass | **NOT STARTED** | never reached; A1.6 |
| generated albedo | **PARTIAL** | library composite × tint only — the art gap (A2) |
| UV / decimate / rig / LOD / assembly | **WORKS** | no VRAM wall; bake 5.4 s / 9.3 s |
| AAA-PC assembly (parts, sockets, per-part bakes) | **WORKS** | 120 000 tris, 1 366 px/m, 4 parts, `aaa_pc` PASS |
| full LOD chain (120K→60K→25K→10K) | **PARTIAL** | profile declares it; only LOD0 is built |
| material-slot transfer audit | **PARTIAL** | slots transfer by nearest surface, unaudited |
| vision gate | **WORKS** | certified, 7.0 across five features, empty defect list |
| clips / animation | **PARTIAL** | 9 clips, all **transferred** from the reference corpus (A5) |
| faction docs: canon, 7 kits, unit cards, worlds | **WORKS** | 70 cards, 9 biomes, gate 9/9 |
| doc consistency gate | **WORKS** | `tools/spec/check_faction_docs.py` 9/9 |
| generated art: Iron Directorate | **PARTIAL** | 8 of 10 units; 6 sheets need re-running (R13/R14 defects) |
| generated art: Wreckstorm | **WORKS** | 12 of 12 units incl. beasts and warbeast |
| generated art: Cinderborn / Bloom / Revenants / Corsairs | **PARTIAL** | 1 unit each of 11 / 9 / 8 / 8 |
| generated art: Concord | **PARTIAL** | chassis + drones + tiers; 8 planned units unrendered |
| image generation access | **LOST** | vendor ended an 18-month term after ~11 months; no local fallback at this quality on 8 GB. 54 sheets + 70 cards survive; prompts for the next batches are written and waiting |
| master meshes from existing sheets | **RUNNING** | `tools/batch_sheets_to_mesh.sh` over 25 units; log `output/sheets/batch.log` |
| unmapped sheets (utility mechs, biomech) | **DECIDE** | assign to Directorate logistics / Forge+Hive props, or discard |
| DoW2 reference corpus | **WORKS** | 45 units live, 542 actions, scorecard 82–95 % (Track B) |
| sprite tier (8-dir atlases) | **WORKS (legacy)** | superseded for 3D; still shipped for some screens |
| environment kit | **PARTIAL** | 904 props — **all borrowed** from the reference corpus; 1 ground tile; 6 authored parcels vs 172 |
| environment art generation (own art) | **QUEUED** | 25 prompts written (`env_ground_*`, `env_vista_*`, `env_cover_*`); staged plan in the render queue; 65 gens across ~6 windows |
| biome kits (ground, structure, cover, dressing, decals, vista) | **NOT STARTED** | specified in `WORLDS_AND_BIOMES_KIT.md`; no own-art kit exists yet |
| faction dressing layer for maps | **SPECIFIED, NOT BUILT** | `TODO.md` §1c in the game repo + `BOARD_GRAMMAR.md`; needs `faction_provenance` on the 904 props |
| prefab programme (P0–P7) | **NOT STARTED** | researched, `PREFAB_PIPELINE.md`; P0 material spine first |
| board / plot generator | **WORKS** | 7 plot types, cover within 2 %, 0 sealed pockets |
| roster balance rows for new units | **DECIDE** | deliberately unset: Concord chassis/drones/choir, Wreckstorm beasts |
| unit rulings pending | **DECIDE** | `warp_riders`, `tomb_obelisk`, `neon_runner`, `hulk_frigate` |
| shape-model training | **NOT STARTED (by decision)** | A6/A8: do not train shape |
| motion training | **NOT STARTED (by decision)** | A5/A8: retarget, do not train |

## R9. Standing rules (learned, do not relearn)

**Track A rules (2026-11-24, each one paid for):**

- **Never make a whole model, grid or atlas the atomic unit.** State the peak in the log and the
  manifest, or the stage is not finished (A0).
- **An OOM is a granularity fault until proven otherwise.** Four recorded OOMs, four wrong-grained
  attempts. Reach for block streaming before resolution, and resolution before quantisation.
- **Streaming is lossless; tiling and quantisation are not.** Do not accept a seam or a numerical drift
  to save memory when time can pay for it instead.
- **Granularity decides the speed of the same technique** (12.3 s/it vs ~4.5 min/it). Per-tensor
  streaming is PCIe-dominated; per-block with pinned async is nearly free.
- **A 20 MiB failure on a 3.65 GiB model is not a hardware verdict.** Do the arithmetic: largest tensor
  ÷ model size is the headroom you have not used.
- **Time is the budget; say the number.** 15–40 min per textured asset is acceptable and must be written
  down, or the next session will call it a regression.
- **Train the small models, retarget the motion, manufacture the data.** Shape training and motion
  training are not the answer at 8 GB / 31 GB.
- **The IP line is a gate, not a preference**: a shipped unit names no reference-corpus file in its
  manifest (A7).

**Track B rules:**

- **Use the community importer for assembly.** Do not rebuild bone construction or pose conversion by
  hand; the recipe is in `docs/DOW2_COMMUNITY_TOOLCHAIN.md`.
- **Prune states and LoDs per part** to `healthy` + the lowest LoD that part ships.
- **Materials are opaque unless `dow2_alphaTest` says otherwise.** A `BLEND` material is drawn without
  depth writes and sorts per object: that is the see-through unit and the part that vanishes at an
  angle.
- **Skip `chapter_*` blocks** — they are DLC swaps for the same slot, not extra parts.
- **Match bones by name against the armature's own names**, case-insensitively.
- **Never trust a numeric gate without a render.** A rigid mesh measures 0 % tearing.
- **Judge poses against the shipped game**, not from imagination.
- **A build that does not print `EXPORTED` is a failure**, whatever Blender's exit code says.
