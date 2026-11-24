# Render protocol — the commands, the costs, and the verified traps

**Created 2026-11-24.** This is the one page that answers "how do we render here". If a render is not one of
the commands below, it is an improvisation — and improvisation is where sessions lost time: on 2026-11-24 two
review renders were written from scratch and both failed on guessed facts (`BLENDER_EEVEE_NEXT` does not
exist in this build; a broken addon PIL kills background runs without `LD_LIBRARY_PATH`).

**Rule: do not write another preview script.** Need a new angle, a texture mode, a wireframe? Add a view or
a flag to `render_review.py`. Five overlapping preview paths is how this happened the first time.

---

## 1. The entry points

| job | command | output | measured on this box |
|---|---|---|---|
| **review a mesh** (the standard) | `tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- --glb X --out DIR` | `review_{front,side,back,three_quarter}.png` + `review.json` | **1.0 s for 4 views, 3 s wall** incl. Blender start |
| review with materials | same, `--material` | same | 1–3 s |
| visual-gate ortho proof | `blender -b -P tools/blender/ortho_proof.py -- --glb X --out DIR --id NAME` | 3 orthographic silhouettes | seconds |
| material-library preview | `tools/blender_run.sh --job render -- -b -P tools/blender/preview_unit_materials.py -- --glb X --library … --out DIR` | 1280×960 EEVEE, front + three-quarter | seconds |
| 8-direction sprite master | `master_render.py` (via `render_master.py` / `parametric_prop.py`) | per-direction masters + masks, no AA | sprite timings in `AGENTS.md` |
| bakes (normal/AO) | `aaa_bake.py`, `bake_normal_maps.py`, `bake_ao_maps.py` | maps at the requested resolution | **5.4 s normal / 9.3 s AO** at 4K (AAA run) |
| mesh numbers only | `inspect_mesh.py --render` | `mesh_report.json` | seconds |

**Guardrails that already exist and are not optional:** `tools/blender_run.sh --job <job>` enforces the VRAM
floor from `tools/gpu_policy.py` (`render` 2200 MB, `bake` 3600 MB, `shape` 5600 MB) and the job's
resolution/samples profile. One GPU job at a time; textures ≤2K; no volumes; EEVEE for previews, Cycles only
where a bake or a final frame needs it.

## 2. What a review render must show

- **four views**: front, side, back, three-quarter — one is not a review, and a three-quarter alone hides a
  collapsed back;
- **clay** by default, so form and silhouette are judged rather than lighting; `--material` only when the
  question is about materials;
- 700 px per view, dark neutral background, three-point area light, no bloom, no rim trickery;
- the JSON beside it (`review.json`) carries bounds and per-view timing — a mesh whose `bounds` are
  implausible is a defect before any picture is looked at (the Carnifex shipped at 1.26 × 2.40 × 1.36
  because every gate it passed was scale-invariant).

## 3. Verified environment facts (this box, 2026-11-24)

| fact | detail |
|---|---|
| Blender | 5.1.0, build 2026-03-17, headless `-b` works |
| engine identifiers | this build exposes `BLENDER_EEVEE`, `BLENDER_WORKBENCH`, `CYCLES`. **`BLENDER_EEVEE_NEXT` errors.** Query `bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items` and pick — `render_review.py` does |
| addon PIL | a broken user addon kills background runs; set `LD_LIBRARY_PATH=~/.config/blender/5.1/scripts/addons/modules/PIL.libs` when it does |
| script args | after `--`, always: `blender -b -P script.py -- --glb …` |
| import/export ops | `bpy.ops.import_scene.gltf`, `bpy.ops.export_scene.gltf(export_format='GLB')`, `bpy.ops.wm.stl_import/stl_export`. There is no `bpy.ops.wm.export` |
| mesh access | `mesh.vertices` prop arrays are **not sliceable**; use `foreach_get('co', np.empty(n*3))` |
| object lifecycle | after `bpy.data.objects.remove()`, re-set `view_layer.objects.active` before `mode_set`, else "Context missing active object" |
| voxel remesh | `bpy.ops.object.voxel_remesh()` takes **no** kwargs in 5.1; `object.remesh_mode` does not exist |
| img23d meshes | the hy3d mesh is a flat slab: thickness on Z, front +Z, up +Y. Any camera on ±Y sees an edge-on sliver unless you rotate X first |
| STL units | silent; decide the convention and apply `apply_scale(1000)` from model space, then re-verify extents |
| GPU | RTX 3070 Ti 8 GB, shared with the desktop (~1.4 GB used). `gpu_policy` waits rather than killing apps |

## 4. Measured costs, so the next job is budgeted not guessed

| job | measured |
|---|---|
| review render, 4 views @700 px, EEVEE 16 samples | **1.0 s** render, 3 s wall |
| multiview shape, octree 384, 50 steps, 4 views | **158.6 s** (shared desktop) |
| 4K normal bake / AO bake | 5.4 s / 9.3 s |
| sprite frame, fast/standard/high (Cycles, from `AGENTS.md`) | ~5 s / ~22 s / ~43 s |
| texture diffusion stage (when it runs) | 15–40 min per asset, expected |

## 5. What this protocol does not cover

- **8-direction sprite capture** — `master_render.py` and `docs/RENDERING_STANDARDS.md` (camera contract,
  colour management, the 8-direction lighting trap).
- **Interactive investigation** — Blender MCP, per `docs/BLENDER_MCP.md`: it finds the cause, a script
  encodes the fix, a gate proves it.
- **Judging the render** — the vision gate (`tools/review/gemini_ask.py`, `tools/review/vlm_critic.py`) and
  the human review; a render is not a verdict.

## 6. Where this is enforced

- `tools/blender_run.sh` + `tools/gpu_policy.py` — VRAM floors and job profiles.
- `render_review.py` — the only review entry point, engine-agnostic, timing-instrumented.
- `tools/sheet_to_mesh.sh` — prints the review command as the next step of the sheet→mesh chain.
- `docs/3D_ASSETS.md` — the tool table points here for review renders.
