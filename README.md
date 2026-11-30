# Asset-Pipeline for Imperium of Ash

## Start here: which pipeline?

| Target | Entry point | Doc |
|---|---|---|
| **DoW2 source import → game-ready units** (current work) | `tools/build_source_lab_all.sh`, `tools/blender/dow2_build_unit.py`, `tools/rig_fidelity.py` | [`docs/DOW2_STANCE_REFERENCE.md`](docs/DOW2_STANCE_REFERENCE.md), [`docs/DOW2_ANIMATION_DECODE.md`](docs/DOW2_ANIMATION_DECODE.md) |
| 3D units from generated art (img23d) | `tools/blender_run.sh`, `tools/img23d/`, `tools/pbr/`, `tools/glb_contract.py` | [`docs/3D_ASSETS.md`](docs/3D_ASSETS.md) |
| 2D sprite atlases, tiles, UI, props (**legacy** — only the Phaser fallback reads them) | `tools/pipeline_cli.py` | this file, `docs/PIPELINE_V2.md` |
| Investigating a rig interactively (Blender MCP) | `docs/BLENDER_MCP.md` | that file |

The 3D paths have acceptance gates (`tools/glb_contract.py`, `tools/rig_fidelity.py`) and a VRAM
policy (`tools/gpu_policy.py`); the 2D path does not. One GPU job at a time on this box.

---

# Current work: importing Dawn of War II units

The active programme is **copying DoW2 units into the game 1:1** — shipped geometry, materials,
weapons, skeleton and animation — and then using them in a **turn-based** combat game. DoW2 is an RTS,
so its locomotion cycles are not what we need: we want its **action library** (aim, fire, reload,
melee, grenade, leap, throw, ability-cast, hit, death), with timings and events, triggerable from our
action system.

## Where it stands (honest status)

| piece | state |
|---|---|
| geometry, UVs, shipped skin weights | **working** — `tools/dow2/chunky_mesh.py` decodes positions, UVs and the per-vertex bone indices/weights |
| unit assembly from the shipped wargear | **working** — `tools/dow2/parts.py` resolves `render_models` (armour + head + accessories) and de-duplicates quality tiers |
| materials | **working for the diffuse channel** — `tools/dow2/dds_to_png.py` + material-name resolution; the other channels (`_nrm`, `_spc`, `_ocl`, `_emi`) are not wired yet |
| skeleton | **working** — `tools/hkx/hkxread.py` decodes `hkSkeleton` (bones, parents, reference pose) |
| rig + skinning | **working** — optimal one-to-one assignment of the shipped bone indices, source textures applied |
| clips | **partial, and this is the real gap** — see below |
| weapon hold | authored per weapon in `WEAPON_HOLD`; a true 1:1 needs the shipped weapon model bound identity to `Bip01 R Weapon` (geometry is authored in character space at the hand) |

**Why clips are partial.** Each shipped clip file carries a skeleton whose *reference pose is that
clip's pose*, plus delta-compressed tracks. We currently use the reference pose, so a unit is exact
for the clip it was rigged from and approximate for the rest of its loadout. Measured: rigging on
`guardsman.hkx` and applying `fb_idle_stand_01` gives every bone a ~180° delta (a frame difference,
not a pose) and 23 % torn edges; rigging on `fb_idle_stand_01.hkx` itself measures **0.000 torn /
0.000 inverted** and renders a complete, textured guardsman holding a lasgun.

The fix is to decode the animation tracks. `hkAnimationBinding` and
`hkDeltaCompressedSkeletalAnimation` are both present in the files; the header is located
(`fb_idle_stand_01`: type 2, 7.333 s, 46 tracks, numberOfPoses 221, blockSize 8, implied 30.1 fps) and
the remaining work is the quantisation/block decode, validated by requiring **frame 0 to reproduce the
file's own `referencePose`**. Full state and next steps:
[`docs/DOW2_ANIMATION_DECODE.md`](docs/DOW2_ANIMATION_DECODE.md).

## Run it

Requires Blender 5.1 on `PATH` and Python 3 with Pillow. **You do not need Dawn of War II installed:**
the exact subset of the shipped data the pipeline reads (285 files, 8.4 MB compressed) is published as a
release asset, with a hash-pinned fetcher.

```bash
# 1. get the source assets (no game install needed) — verifies sha256 before unpacking
python3 tools/sources/fetch_sources.py --out ~/dow2-sources
export DOW2_RETRIB=~/dow2-sources
```

See [`docs/SOURCE_ASSETS.md`](docs/SOURCE_ASSETS.md) for exactly what is in that package, how to rebuild
it, and the licensing/provenance posture.

```bash
# DOW2_RETRIB is either the fetched source pack or your own extracted game data
IG=$DOW2_RETRIB/sga_art/000_data/DATA/art/race_ig

# build one unit from the shipped data (parts + rig + shipped clips + textures)
tools/build_source_lab.sh dow_ig_guardsman \
  "$DOW2_RETRIB/attrib-decoded/wargear/wargear/core/race_imperial_guard/armor/flak_common.txt" \
  "$IG/troops/gaurdsman/animations/range_burst/fb_idle_stand_01.hkx" \
  "$IG/troops/gaurdsman/animations/range_burst" \
  ../Imperium-of-Ash/frontend/public/assets/models/weapons/lasgun.glb 1.85

# the whole lab set (one unit per faction, with the per-unit table and its documented gaps)
tools/build_source_lab_all.sh

# the gate that decides whether a build is usable: tear / inversion / interpenetration / displacement
python3 tools/rig_fidelity.py output/source_lab/work/dow_ig_guardsman/dow_ig_guardsman.glb --clip fb_idle_stand_01
```

`tools/rig_fidelity.py` fails a mesh that tears **or that does not move** — a rigid mesh measures 0 %
tearing and is not a passing unit.

## Read next

- [`docs/TRAPS.md`](docs/TRAPS.md) — the symptom-keyed ledger of every failure this pipeline has
  already paid for: what you see → the measured cause → the fix → the gate that now catches it.
  Read it before debugging a failed build; `python3 tools/trap_audit.py` counts the ungated rows.
- [`docs/HANDOFF_TURN_BASED.md`](docs/HANDOFF_TURN_BASED.md) — the self-contained brief for whoever
  picks this up next: goal, what is done, the decode critical path, commands, MCP policy and the rules.
- [`docs/DOW2_STANCE_REFERENCE.md`](docs/DOW2_STANCE_REFERENCE.md) — how DoW2 units actually stand,
  the loadout rule, the part-assembly rule, and the four import rules that work (R1–R4).
- [`docs/DOW2_ANIMATION_DECODE.md`](docs/DOW2_ANIMATION_DECODE.md) — the clip format, the located
  header, and the exact next steps.
- [`docs/BLENDER_MCP.md`](docs/BLENDER_MCP.md) — when to drive Blender interactively through MCP and
  when not to.

---

## Project Zomboid Icon Forge (PZ — not IoA)

`tools/icon_forge.py` (+ `icon_forge.html` and its generated
`icon_forge_data.js`) is an in-house generator for **Project Zomboid** mod
icons (MTCDeathsExpanded). It lives in this pipeline's `tools/` for
convenience, but **nothing it produces belongs to IoA** — outputs go to the
PZ mod repo, never into `assets/`, `configs/` or `output/`.

```bash
# one icon per vanilla occupation (policeoff, fireoff, burgerflipper, ...)
python3 tools/icon_forge.py occupations --out ~/Downloads/mtcde_occupations.png

# contact sheet of random seeded variants
python3 tools/icon_forge.py sheet --count 12 --out ~/Downloads/forge_sheet.png

# refresh the HTML app's data, then open tools/icon_forge.html in a browser:
python3 tools/icon_forge.py --emit-js tools/icon_forge_data.js
```

Styles are parametric: palette, eyes, mouth, hair, headwear, service or
occupation uniform, prop, wound streak, seed. The HTML app exports 32x32 PNGs
(and 8x previews) straight from the browser.

## Quick Start

```bash
# === MATERIALS (one-time, or when adding new materials) ===
python3 tools/pipeline_cli.py materials generate

# === CHARACTER — full pipeline for a single unit ===
python3 tools/pipeline_cli.py character full --config configs/iron_directorate/iron_directorate_line_infantry.json

# === BATCH — generate + render + pack all units in a faction ===
python3 tools/pipeline_cli.py character batch --config-dir configs/iron_directorate/

# === UI — generate UI elements for a theme ===
python3 tools/pipeline_cli.py ui buttons --theme iron_directorate

# === TILES — generate a tile set ===
python3 tools/pipeline_cli.py tile generate --tile-set urban_concrete

# === CRITIC — quality check all rendered units ===
python3 tools/pipeline_cli.py critic batch

# === SYNC — copy atlases to the IoA game repo ===
python3 tools/pipeline_cli.py sync --target ../imperium-of-ash/frontend/public/assets/atlases/

# === QUEUE — manage and process render jobs ===
python3 tools/pipeline_cli.py queue add --unit iron_directorate_line_infantry
python3 tools/pipeline_cli.py queue list
python3 tools/pipeline_cli.py queue run --fast
python3 tools/pipeline_cli.py queue status

# === DASHBOARD — web UI for queue management ===
python3 tools/pipeline_cli.py dashboard

# === DOCTOR — verify tool dependencies ===
python3 tools/pipeline_cli.py doctor
```

## What This Pipeline Does

The pipeline is a unified orchestrator that routes commands to specialised sub-pipelines:

**The product is a 3D isometric game.** The combat scene is a Three.js renderer with a pitched
perspective camera over a 2 m-tile board, and units are 3D GLB meshes with a skeleton and animation
clips. There is **no 2D sprite path in the product** and **no pixel-art model tier**: the Phaser view is
a fallback behind `?three=0`, and the only thing "pixel" about a model is the optional palette-locked
atlas on our *own* generated masters — a texture treatment on a 3D mesh, not a pixel sprite.

| Asset Type | Entry Point | Input → Output |
|------------|-------------|----------------|
| **Units (3D, current)** | `tools/build_source_lab.sh`, `tools/blender/dow2_build_unit.py` | shipped DoW2 wargear + skeleton + clips + textures → rigged, textured, animated `.glb` |
| **Units (3D, generated art)** | `tools/blender_run.sh`, `tools/img23d/`, `tools/pbr/` | generated concept/orthos → base mesh → retopo → rig → bake → `.glb` |
| **PBR Materials** | `tools/pipeline_cli.py materials` | Math noise → PBR texture maps → Blender material library |
| **Tiles / props (3D)** | `tools/blender/parametric_prop.py`, the prop-import route | authored or imported geometry → `.glb` kit pieces |
| **2D atlases (legacy)** | `pipeline_cli.py character` | JSON config → rigged .blend → 208 rendered frames → palette-locked atlas |
| **UI elements** | `pipeline_cli.py ui` | Theme config → Pillow-generated PNG sprites (buttons, panels, dividers, icons) |

All deterministic, all scriptable, all free. The 3D routes are gated (`glb_contract.py`,
`rig_fidelity.py`); the legacy atlas route is gated by `critic.py`.

## Repository Layout

```
asset-pipeline/
├── .pi/skills/asset-pipeline/SKILL.md  # AI assistant skill (loaded automatically by pi)
├── .pipeline_version                    # Current version tag
├── AGENTS.md                           # Master rules for AI assistants
├── README.md                           # This file
├── development.md                      # Dev log: issues, decisions, metrics
│
├── configs/                            # Unit JSON configs
│   ├── iron_directorate/               #   9 Iron Directorate unit configs
│   ├── cinderborn/                     #   9 Cinderborn unit configs
│   ├── parasitic_bloom/               #   2 configs
│   ├── harmonic_collective/           #   2 configs
│   ├── chrono_revenants/              #   2 configs
│   ├── wreckstorm_clans/              #   2 configs
│   ├── void_corsairs/                 #   2 configs
│   ├── vehicles/                      #   3 vehicle configs
│   ├── creatures/                     #   1 creature config
│   └── insectoids/                    #   2 insectoid configs
│
├── assets/
│   ├── pbr_textures/                   # 10 procedural PBR material sets
│   ├── materials/                      # Blender material libraries
│   │   └── grimdark_scifi/             #   3D PBR library + albedo/normal/rough/metal maps
│   ├── palettes/                       # grimdark_64.gpl
│   └── units/                          # Per-asset model + render output
│
├── tools/
│   ├── pipeline_cli.py                 # UNIFIED CLI entry point (always use this)
│   ├── batch_pipeline.py               # Batch post-process + pack
│   ├── critic.py                       # Automated quality metrics
│   ├── render_queue.py                 # Render job queue manager
│   ├── queue_dashboard.py              # Web UI for queue management
│   ├── schedule_render.sh              # Cron/at scheduler script
│   ├── generate_status_icons.py        # 32×32 status effect icons
│   ├── generate_ui_elements.py         # UI button/panel/divider generation
│   ├── sync_to_ioa.py                  # Extract & copy to IoA repo
│   │
│   ├── blender/
│   │   ├── create_material_library.py  # Build grimdark_materials.blend
│   │   ├── parametric_unit_generator.py # JSON config → rigged .blend (humanoid)
│   │   ├── parametric_vehicle_generator.py # JSON config → rigged .blend (vehicle/creature/insectoid)
│   │   ├── render_8dir_v2.py           # 8-dir render with Cycles/Eevee + GPU fallback
│   │   └── tile_generator.py           # Procedural isometric tile generation
│   │
│   ├── gimp/
│   │   └── batch_pixelate.py           # Downscale + palette quantize
│   │
│   ├── pbr/
│   │   ├── gen_procedural_textures.py  # PBR texture generator (10 materials)
│   │   ├── build_material_manifest.py  # 3D library demand plan + prompts
│   │   ├── derive_maps.py              # sheet -> seamless albedo/normal/rough/metal
│   │   └── build_blender_library.py    # 3D material .blend (box projection)
│   │
│   ├── glb_contract.py                 # 3D acceptance gate (tris/UV/clips/skin)
│   ├── gpu_policy.py                   # VRAM budgets, job profiles
│   ├── blender_run.sh                  # VRAM-guarded Blender launcher
│   │
│   └── packer/
│       └── pack_sprites.py             # Atlas packer + JSON metadata + LOD
├── docs/
│   ├── 3D_ASSETS.md                    # 3D asset tools, contract, GPU policy (start here)
│   ├── PIPELINE_V2.md                  # Parametric/2D architecture reference
│   ├── PARAMETRIC_CONFIG.md            # JSON config schema
│   ├── BLENDER_WORKFLOW.md             # Blender setup guide
│   ├── STYLE_GUIDE.md                  # Visual identity spec
│   └── AI_GENERATION.md                # AI prompting guide
│
└── output/
    └── v0.4.0/                         # Current output version
        ├── (character atlases)
        ├── ui/<theme>/                 # Generated UI elements
        └── tiles/<tile_set>/           # Generated tile textures
```

## Pipeline Architecture (v3)

The pipeline has evolved through three generations:

| Stage | v1 (Legacy) | v2 (Previous) | v3 (Current) |
|-------|-------------|---------------|--------------|
| **Entry** | Per-tool scripts | Per-tool scripts | **Unified CLI** (`pipeline_cli.py`) |
| **Characters** | Emission shaders | PBR + Eevee | **PBR + Cycles + GPU fallback** |
| **Animations** | Static poses | Subtle (1-9px) | **Bold (15+px frame diffs)** |
| **Materials** | 5 flat colours | 5 PBR sets | **10 PBR sets (5 NPC factions)** |
| **Tiles** | — | — | **Procedural tile pipeline** |
| **UI** | Ad-hoc script | — | **Theme-based UI pipeline** |
| **Geometry** | 630 vertices | — | **822 vertices, codpiece/tabard** |
| **Quality** | Manual check | Critic script | **Critic + visual checklist + batch** |
| **Non-humanoid** | — | — | **Vehicle, creature, insectoid body templates** |
| **Skill** | — | AGENTS.md only | **Pi skill + AGENTS.md** |

### Character Pipeline (v2 → v3 Improvements)

- **Animation intensity**: Rotation amplitudes increased 3-8× across idle/walk/attack/hurt/die. Frame diffs now 15+ pixels at 96×128.
- **Geometry detail**: Primitive segment counts increased (12→24), subsurf levels increased (1→3). 30% more vertices.
- **Side-profile**: Shoulders widened (0.26→0.30), legs spread (0.08→0.10), codpiece/tabard geometry added for E/W silhouette.
- **GPU fallback**: Auto-detects CUDA/OptiX devices, falls back to CPU if no GPU found.
- **Render modes**: `--fast` (16 samples) for iteration, `--samples N` for quality control.

### Materials Expansion

10 procedural PBR material sets covering all 7 IoA factions:

| Faction | Materials | Status |
|---------|-----------|--------|
| Iron Directorate | grimdark_metal, grimdark_leather, grimdark_fabric, imperial_gold | ✅ v2 |
| Cinderborn | chaos_rust, grimdark_metal, grimdark_leather | ✅ v2 |
| Parasitic Bloom | **bio_flesh**, grimdark_leather | ✅ v3 |
| Harmonic Collective | **chrome_white**, grimdark_metal | ✅ v3 |
| Chrono Revenants | **cyan_bone**, grimdark_metal | ✅ v3 |
| Wreckstorm Clans | **red_rust**, grimdark_metal, grimdark_leather | ✅ v3 |
| Void Corsairs | **black_silver**, grimdark_leather | ✅ v3 |

## Design Philosophy

1. **3D, isometric, in-engine.** Units are real meshes with real skeletons, rendered by Three.js in a
   pitched perspective tactical view. Nothing is pre-rendered to a sprite.
2. **Copy the shipped game where a shipped game exists.** A DoW2 body is authored geometry with a
   shipped rig, skin weights, materials and animation; importing it beats generating an approximation.
   Generated art is for what no game ships (our own factions' silhouettes, props, environments).
3. **Faction identity comes from mesh, material and silhouette** — not from a palette filter applied to
   everything. An imported asset keeps its source colour scheme.
4. **Fully Automated**: single command → complete asset set. Zero manual Blender clicking.
5. **Deterministic**: same config + same scripts = identical output. Git-trackable, reproducible.
6. **Measured, not asserted.** Every stage has a numeric gate, and every pose or silhouette also gets a
   render — a rigid mesh measures 0 % tearing, so a number alone is never acceptance.
7. **Provenance is preserved.** A clip keeps its shipped name (`fb_idle_stand_01`, not `idle`) so it can
   always be traced back to the file it came from.

### Legacy 2D rules (sprite atlases only — do not apply these to GLB work)

- Pre-rendered 3D to 2D (the Fallout/Diablo 2 method); true 8 directions, no mirroring; palette-locked
  to `grimdark_64`; 96×128 character frames at 12 FPS. These describe the Phaser fallback's atlases,
  which no longer define the product's look.

## Render Queue & Dashboard

The render queue system allows you to queue units for rendering during the day and process them when the machine is idle (night, lunch break, etc.).

### Web Dashboard

```
http://localhost:8082    # (port auto-increments from 8080)
```

Launch with:
```bash
python3 tools/queue_dashboard.py                # default port (8080+)
python3 tools/pipeline_cli.py dashboard          # same, via CLI
python3 tools/queue_dashboard.py --port 9090     # custom port
python3 tools/queue_dashboard.py --host 0.0.0.0  # accessible from LAN
```

**Dashboard features:**
- Live render progress bar with frame count and percentage
- Queue status: queued/running/done/failed counts
- Job list with status badges and remove buttons
- **Render Now** — start processing immediately
- **Pause / Resume** — pause after current job finishes; resume later
- **Stop** — kill current render process
- Schedule time input (default 00:00) with **Install Cron** button
- Add unit to queue via text input
- Live log tail expander

### CLI Queue Management

```bash
# Add units to the queue
python3 tools/pipeline_cli.py queue add --unit iron_directorate_line_infantry
python3 tools/pipeline_cli.py queue add --unit cinderborn_cinder_cultist --priority 1

# List / status
python3 tools/pipeline_cli.py queue list
python3 tools/pipeline_cli.py queue status

# Process all queued renders (run when machine is idle)
python3 tools/pipeline_cli.py queue run --fast

# Pause (finishes current job, then stops)
python3 tools/pipeline_cli.py queue pause

# Resume (removes pause, starts processing again)
python3 tools/pipeline_cli.py queue resume

# Clean stale jobs (reset "running" → "queued" after crash)
python3 tools/pipeline_cli.py queue clean

# Clear completed/failed jobs
python3 tools/pipeline_cli.py queue clear --status done failed

# Remove a specific job
python3 tools/pipeline_cli.py queue remove --id 3
```

### Scheduler / Nightly Automation

```bash
# One-off: schedule for 2am
at 02:00 -f tools/schedule_render.sh

# Via cron (set via dashboard or manually):
crontab -e
# 0 0 * * * /path/to/tools/schedule_render.sh --fast >> /path/to/output/nightly_render.log 2>&1
```

The scheduler script handles:
- Lock files (prevents overlapping runs)
- `systemd-inhibit` (prevents sleep during renders)
- `nice` priority (yields CPU to interactive tasks)
- Per-job logging to `output/render_logs/`

### Crash Recovery

The queue system is resilient:
- **Queue file on disk** (`output/render_queue.json`) — survives reboot
- **Progress file** (`output/render_progress.json`) — real-time frame tracking
- **Auto-recovery** — `queue run` resets stale "running" jobs
- **Already-rendered detection** — skips units with existing output on disk
- **Per-job logging** — every render has its own log in `output/render_logs/`

## IoA Integration

- **Game**: React frontend + **Three.js** combat renderer (3D). `frontend/src/three/` is the product
  renderer; the Phaser view survives only as a fallback (`?three=0` or
  `localStorage ioa_combat_renderer=phaser`).
- **View**: isometric tactical framing with a **pitched perspective camera** (XCOM-style), not an ortho
  camera and not a 2D projection.
- **Board**: 3D grid, **2 m tiles** (`frontend/src/three/gridMath.ts`), metres throughout.
- **Units**: `.glb` meshes with a skeleton and named clips, loaded from
  `frontend/public/assets/models/units/` (48 IoA masters) and `.../units/dow/` (97 imported DoW2
  bodies). The rig lab under `.../units/lab/` holds the source-built DoW2 units.
- **Animation**: real-time skeletal animation driven by the action state machine; clips are the shipped
  DoW2 names resolved through `frontend/src/three/unitLoadouts.ts`.
- **Legacy 2D atlas format** (Phaser fallback only): multi-atlas PNG + JSON, RGBA8888, pivot
  bottom-centre, 96×128 frames at 12 FPS; synced with
  `python3 tools/pipeline_cli.py sync --target <ioa_atlases_path>`.

## Current Output

**145 unit GLBs**: 48 IoA faction units plus 97 imported DoW2 troop bodies (IG, Chaos, Eldar, Ork,
Tyranid, Necron, Tau), each carrying a skeleton and a clip set. The rig lab holds six source-built DoW2
units built end to end from the shipped data.

The sprite-era table below is retained for the legacy atlas route (34 configs × 8 directions × 5
animations); it no longer describes what the game renders:

| Faction | Playable | Units | Status |
|---------|----------|-------|--------|
| Iron Directorate | ✅ Playable | line_infantry, command_officer, pathfinder_scout, storm_talons, ashrim_raiders, suppression_team, ironclad_warden, logistics_engineer, ironclad_high_command, **predator_tank** (10) | ✅ Generated, .blend, partial render |
| Cinderborn | ✅ Playable | cinder_cultist, voidtouched_legionnaire, cinder_wraith, soul_weaver, ashbound_artificer, zealot_captain, son_of_ciner, ash_stalker, warlord (9) | ✅ Generated, .blend, partial render |
| Parasitic Bloom | ❌ NPC | bloated_swarm, toxic_reaver, **swarm_beast** (3) | ✅ Configs + .blend, render pending |
| Harmonic Collective | ❌ NPC | precision_drone, logic_weaver, **gun_drone** (3) | ✅ Configs + .blend, render pending |
| Chrono Revenants | ❌ NPC | time_soldier, chrono_guardian, **chrono_scarab** (3) | ✅ Configs + .blend, render pending |
| Wreckstorm Clans | ❌ NPC | wreck_raider, scrap_boss, **battle_wagon** (3) | ✅ Configs + .blend, render pending |
| Void Corsairs | ❌ NPC | void_raider, shadow_blade, **shade_swarm** (3) | ✅ Configs + .blend, render pending |

**Body type breakdown:** 28 humanoid, 3 vehicle (predator_tank, battle_wagon, gun_drone), 1 creature (swarm_beast), 2 insectoid (chrono_scarab, shade_swarm)

**Quality metrics** (line_infantry baseline, v0.4.0):
| Metric | Value | Target | Status |
|--------|-------|--------|--------|
| Frames passing critic | 234/234 | 100% | ✅ |
| Alpha coverage (N/S) | 14-15% | 10%+ | ✅ |
| Alpha coverage (E/W) | 8.4% | 6%+ | ✅ |
| Edge density | 1.7-2.9% | 1.5%+ | ✅ |
| Materials available | 10 sets | — | ✅ |
| Animation frame diffs | 15+ px | 15+ px | ✅ |

## DoW Asset Import (external game assets)

Authentic Relic Dawn of War models (SGA v2 archives, Definitive Edition) import
into the pipeline as geometry + material sources:

```bash
# extract + convert a WHM model to OBJ (shims the Definitive RSGM v4 format)
python3 tools/dow/whm_v4_patch.py /path/to/boyz.whm
# decode material atlases from RSH containers
python3 tools/dow/rsh_extract.py ork_textures ork_pngs
# texture, klan-tint, render facing camera (DOW_ATLAS_DIR overrides atlas dir)
DOW_ATLAS_DIR=ork_pngs blender -b -P tools/dow/blender_ork_import.py -- \
    --obj boyz.obj --out render.png --tint "0.55,0.10,0.08"
```

Pixel variant (PZ sub-pipeline): `pz/pixel/pixelise.py --style rotbile --size 128`
+ `pz/pixel/verify_pixel_asset.py`. Full reference: `docs/DOW_IMPORT.md`.

## Documentation

| Document | Purpose |
|----------|---------|
| `.pi/skills/asset-pipeline/SKILL.md` | **Pi skill** — auto-loaded when working in this directory. Full standards, architecture, and workflow reference. |
| `AGENTS.md` | Legacy master rules for AI assistants |
| `docs/PIPELINE_V2.md` | Pipeline architecture, component reference, data flow |
| `docs/BLENDER_WORKFLOW.md` | Blender setup, camera rig, PBR materials, render workflow |
| `docs/PARAMETRIC_CONFIG.md` | JSON config schema, all fields, example configs |
| `docs/STYLE_GUIDE.md` | Visual identity, resolution tables, palette specs |
| `docs/DOW_IMPORT.md` | Dawn of War asset import: SGA v2 archives, WHM v4 (Definitive) → OBJ, RSH atlases, klan-tinted renders, pixel variant |
| `docs/AI_GENERATION.md` | AI prompting guide |
| `development.md` | Development log: issues, decisions, metrics, session notes |

## Tool Dependencies

All free, all open-source:
- **Blender 5.1** (3D modeling + Cycles rendering)
- **Python 3.14** with **Pillow** + **numpy** (textures, post-processing, UI generation)
- No GIMP, no Aseprite, no ComfyUI, no paid services required

## License

MIT — Tools and scripts are open. Game assets belong to Imperium of Ash project.
