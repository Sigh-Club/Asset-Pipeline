# Local Generation Service — Longman (access, capability, limits)

> **Built and measured 2026-11-26/27.** This is the operational contract for the
> image-generation box on the ML350p ("Longman"). It exists so any agent working on
> models, environmentals, UI art or textures can use it correctly without
> re-deriving what it can and cannot do. Every number below was measured on this
> hardware, not estimated.

## 1. What it is

A CPU-only ComfyUI instance on a Proxmox container, wired into the asset pipeline as
the **free, local, reproducible** generator — concepts, orthographic turnarounds,
tileable albedo, mattes, upscales and vector traces.

| Item | Value |
|---|---|
| Container | CT 101 `comfyui` on PVE host `pve` (ML350p Gen8) |
| Address | **192.168.1.213** — web UI `http://192.168.1.213:8188` |
| SSH | `ssh comfyui` (alias in `~/.ssh/config`; root, key-only) |
| Service | `comfyui.service` (systemd, `User=comfy`, `Restart=on-failure`, `Nice=10`, `CPUWeight=50`) |
| Compute | 12 vCPU of an E5-2697 v2, 24 GB RAM, **no GPU** (`--cpu`), torch 2.15.0+cpu |
| Install root | `/opt/comfyui/app` (ComfyUI 0.46.0), venv `/opt/comfyui/venv` |
| Models | `/opt/comfyui/models` (separate mount — repointing storage does not touch the install) |
| Outputs | `/opt/comfyui/output` (PNG), `/opt/comfyui/input` (source images for img2img) |
| Scripts | `/opt/comfyui/bench.py`, `gen.py`, `test3.py` (upscale), `test4.py` (matte), `fetch-models.sh` |
| CLI tools | `vtracer` (vectorise), `rembg` (matte, `rembg i in.png out.png`), both in `/opt/comfyui/venv/bin` |
| Priority | `Nice=10` + `CPUWeight=50` so the PZ server and SighNet always win contention |

**Nothing in SighNet depends on this box.** If CT 101 dies, no public service breaks.

## 2. Capability, with measured timings

All timings are wall-clock on this CPU, warm cache, 12 threads. Treat them as
planning figures: a job that "should be quick" is not.

| Capability | Node / tool | Measured | Usable for |
|---|---|---|---|
| Text→image, SD 1.5 512² | `KSampler` (euler) | **12.5 s/step** → 8 steps ≈ 1.7 min | fast drafts, palette studies |
| *the same on the workstation GPU* | *see §2b* | ***6.0 s total*** | *anything a human will look at* |
| Text→image, SDXL 512² | SDXL-turbo | ~24 s/step | drafts |
| Text→image, SDXL 1024² | SDXL-turbo 4 steps | **61.8 s/step** → 4 steps ≈ 4.1 min | final concepts |
| Text→image, SDXL 1024² 25 steps | SDXL base | ~62 s/step → **~26 min** | overnight batch only |
| Upscale ×4 | `UpscaleModelLoader` + `ImageUpscaleWithModel` (`RealESRGAN_x4plus`) | **16 s for 256²→1024²**; a 1024²→4096² is ≈16× that (~4 min) | asset upscaling |
| Raster→vector SVG | `VTracerImageToSVG` + `SaveSVGNode` | **8.4 s for 1024²** | logos, icons, flat art, decals |
| Background matte (salient object) | `rembg` CLI (`u2net`) | **37 s for 512², 68 s for 1024²** | product/character cutouts |
| Background matte (high quality) | `BiRefNetRMBG` node | **not viable on CPU** — see §5 | GPU-era only |
| img2img / inpaint | built-in `VAEEncode` + `KSampler(denoise<1)` | ~same cost as txt2img at that size | variations, fixes |

Real measured example (documented for calibration): a 1024² SDXL-turbo, 6-step,
text-heavy prompt completed in **311 s** and produced a coherent night-street scene
with *illegible* signage. That is the honest quality bar at this hardware level.

## 2b. Tier 2 — the workstation GPU (use this for interactive work)

The agent workstation (`Sighnet`, Ryzen 5700X3D, **RTX 3070 Ti 8 GB**, Blender 5.1)
runs the same ComfyUI stack with CUDA. This is the tier for anything where a human or
agent is waiting on the screen; Longman is for unattended batch.

**Wired and measured 2026-11-27:**

| Item | Value |
|---|---|
| Service | `systemctl --user {start,stop,status} comfyui` (unit at `~/.config/systemd/user/comfyui.service`, auto-restart) |
| URL | `http://127.0.0.1:8188` (loopback only) |
| Install | `/home/talzanar/ComfyUI` (0.38.0), venv with torch 2.11.0+cu130 |
| Models | SD 1.5, SDXL base, SDXL-turbo (copied from Longman), `RealESRGAN_x4plus` |
| Nodes | `VTracerImageToSVG` + `SaveSVGNode`, `ImageUpscaleWithModel`, Trellis2 (see §2c) |
| CLI tools | `~/.venvs/asset-tools` — `rembg`, `vtracer` (kept out of the ComfyUI venv on purpose) |
| Benchmarks | `~/bench_ws.py`, `~/upscale_ws.py` |

### Measured: workstation GPU vs Longman CPU

| Job | Longman (CPU) | Workstation (3070 Ti) | Speed-up |
|---|---|---|---|
| SD 1.5 512², 8 steps | 100 s | **6.0 s** | 17× |
| SDXL-turbo 1024², 4 steps | 247 s | **7.5 s** | 33× |
| SDXL base 1024², 20 steps | ~26 min | **15.1 s** | ~100× |
| RealESRGAN ×4 (256²→1024²) | 16 s | **2.0 s** | 8× |

Quality difference is not just speed: the 20-step SDXL base render from the GPU is
crisp enough to use directly as a modelling reference, where the CPU turbo render is
soft and text-illegible. **Use the GPU tier for anything that will be looked at.**

8 GB VRAM is the ceiling: SDXL fp16 fits comfortably; FLUX fp8 needs offloading;
Qwen-Image-Edit (20B) needs a quantised GGUF. Longman's 24 GB RAM cannot compensate
for VRAM — it only helps with model loading.

## 2c. TRELLIS 2 (image→3D) — installed, and running on the 8 GB card via block offload

Fully installed on a **dedicated Python 3.13 environment** (`~/venvs/comfy313`,
torch 2.11.0+cu130) with its own ComfyUI instance on **port 8189**
(`comfyui-trellis.service`). **88 Trellis nodes register** and the whole pipeline
loads: models, dinov3 conditioning, sparse/shape generators, voxel decode, quad
remesh, export.

**Models present (24 GB total):** `microsoft/TRELLIS.2-4B` (16 GB),
`visualbruno/TRELLIS.2-4B-FP8` (7.6 GB), `facebook/dinov3-vitl16-pretrain-lvd1689m`
(632 MB, pulled from the ungated `visualbruno` mirror — no HF token needed).

**What was needed to get it to load** (all recorded because none of it is documented
upstream): the repo's Linux wheels are `cp313` only, so a Python 3.13 venv was built
with `uv`; `pymeshlab` ≥2025 no longer ships the `meshlib` module the node imports —
installing the standalone `meshlib` package fixes it; `o_voxel` needs `plyfile`,
`zstandard`, `opencv-python-headless`, `easydict`; wheels must be installed with
`--no-deps` or pip rebuilds `cumesh` from source against the wrong CUDA.

**BREAKTHROUGH 2026-11-28 — TRELLIS 2 runs on the 8 GB card.**

The OOM was diagnosed to the line: `flex_gemm/ops/spconv/submanifold_conv3d.py`
`_compute_neighbor_cache` requesting 504 MiB while placing the 5.57 GiB decoder. The
fix is **sequential block offload**, implemented locally (not upstream):

- `trellis2/models/sc_vaes/sparse_unet_vae.py` — with `TRELLIS_OFFLOAD_BLOCKS=1` each
  residual block is moved to the GPU only for its own forward and returned to system
  RAM immediately, so peak VRAM is one block instead of the whole network.
- `chunk_size` lowered from the hardcoded 65536 to **8192** (issue #169's fix).
- `trellis2_image_to_3d.py::decode_shape_slat` — OOM backoff loop (halve the decode
  resolution and retry) plus a `Trellis2UnloadAllModels` + `Trellis2CudaReset` node
  inserted before the decoder so the flow model's weights are released first (#168).
- `--disable-cuda-malloc` on the 8189 instance (the async pool cannot be released by
  `empty_cache`, which is why every earlier attempt failed identically).
- `Trellis2ExportMesh` marked `OUTPUT_NODE` (upstream it is not, so ComfyUI prunes the
  export branch and silently discards the mesh).

**Result, measured:** a headless run (`~/bin/trellis_run.py`) produced
**290,869 vertices / 452,558 faces → an 8.9 MB GLB** on the 8 GB RTX 3070 Ti, with the
whole 512-resolution decoder executing. Outputs are in `~/Pictures/Renders/trellis/`.

**Quality is the open problem, not memory.** The first meshes are coarse or fragmented
— the input mattes are poor (a light-grey stone tower on a light-grey background keys
badly with ImageMagick, and `rembg` is not producing alpha in this environment). Next
steps: feed a clean matte (BiRefNet on the GPU tier, or render the object on a
transparent background from Blender as the test input), and tune
`sparse_structure_resolution` (32 is the floor) against `max_num_tokens`.

**What did NOT help**, recorded so nobody repeats it: decode resolution 128/256/512,
shape resolution 256/512, FP8 weights, `--lowvram`, `--novram`, `use_tiled` on/off,
`expandable_segments`, stopping the other ComfyUI instance, or closing the game. The
decoder's *weights* were the wall, and only streaming them helps.

**The GGUF fork** (`Aero-Ex/ComfyUI-Trellis2-GGUF`) is installed with 45 nodes and 14 GB
of models but its dequant produces padded tensors (to_qkv: 1632 vs 1536 columns) — a
bug in that fork, not worth chasing now that the upstream path works.

## 2d. GPU job queue with an idle gate (renders only when the GPU is free)

The workstation GPU is shared with the owner's gaming, so renders must wait rather than compete.
`~/bin/gpu-queue.py` (systemd user unit `gpu-queue.service`, HTTP on **:8190**) is that gate:

- **Submit** `POST /job` with a JSON body; the job is spooled, not started.
- **Gate**: a job starts only when the GPU is effectively idle — no compute process outside the
  allowlist, GPU utilisation not sustained above 60 %, VRAM under 6500 MiB. **Chrome is deliberately
  allowlisted** so video can play during renders; so are the desktop shell, Discord, VS Code and terminals.
- **Hold**: anything else (a game, another CUDA job) leaves the job `pending`. Nothing is dropped and
  nothing stutters.
- **Execute**: `type: comfy` posts a graph to a ComfyUI instance; `type: shell` runs any command
  (Blender `--background`, a Python tool).
- **Review copy**: finished files are copied to `~/Pictures/Renders/gpu-queue/<job-id>/` automatically.

```bash
curl -s -X POST localhost:8190/job -d '{"type":"shell",
  "cmd":["blender","-b","unit.blend","-o","//out/frame_","-f","1"],"timeout":3600}'
curl -s localhost:8190/status
curl -s localhost:8190/job/<id>
```

Config: `~/.config/gpu-queue/config.json`. **Verified 2026-11-27**: a 20-step SDXL job ran through the
queue in 16.9 s and landed in the review folder; a job submitted while a CUDA load held the GPU stayed
`pending` with reason `gpu util 100% sustained`, then executed when the load ended.

## 2e. Review folder — ~/Pictures/Renders

| Path | Contents |
|---|---|
| `~/Pictures/Renders/longman/` | everything in CT 101 `/opt/comfyui/output` |
| `~/Pictures/Renders/workstation/` | everything in `~/ComfyUI/output` |
| `~/Pictures/Renders/gpu-queue/<job-id>/` | per-job output from the GPU queue |

Maintained by `~/bin/pull-renders.sh` on a 5-minute systemd user timer (`pull-renders.timer`). It is
**non-destructive**: an existing file is never overwritten — a re-render of the same name lands as
`name.1.png`. Log: `~/.local/state/pull-renders.log`.

## 2f. Longman as the asset render farm — Blender installed and measured

**Blender 5.1.0 is installed on CT 101** (`/opt/blender-5.1.0-linux-x64/blender`, plus the X/EGL libs it
needs). Measured on a shipped DoW2 unit GLB, 2026-11-28:

| Operation | Longman (12 cores, no GPU) | Workstation (3070 Ti) |
|---|---|---|
| AO bake 512² | **0.4 s** | — |
| AO bake 2048² | **4.1 s** | 9.3 s (AAA run, per `TODO.md`) |
| Cycles render 512², 64 samples | **4.4 s** | — |
| EEVEE render 512² | **26.5 s** (software EGL) | 2.06 s |
| 8-direction set, one unit | ~35 s | ~16 s |
| 49 units × 8 directions | **~29 min** | ~13 min |

**Rules that follow from the measurement:**
- On Longman, **use Cycles CPU, never EEVEE** — EEVEE has no GPU to talk to and falls back to software
  rasterisation, making it 6× *slower* than Cycles.
- Bakes are effectively free there (0.4 s at 512²). There is no reason to bake on the workstation.
- The whole roster's sprite pass is a ~30-minute unattended job.

**What Longman cannot do:** anything needing the GPU — SDXL, Dream Textures, TRELLIS.2. Those stay on the
workstation (or are queued to it through `gpu-queue`).

**Working set to sync** (the repo is 275 GB; this is what Blender needs): `tools/blender` 1.7 MB,
`configs` 360 KB, `assets/materials` 276 MB, `docs` 3.2 MB — **~300 MB**. `tools/img23d` (8.7 GB) and
`tools/train` (8.5 GB) are model weights and stay on the workstation.

### 2f.1 Certified run — one unit generated and rendered on Longman (2026-11-28)

The whole Blender chain was exercised on CT 101 with no workstation involvement:

| Step | Command | Measured |
|---|---|---|
| Sync working set | `tools/blender`, `configs`, `assets/materials`, `assets/pbr_textures` | 281 MB |
| Generate unit | `parametric_unit_generator.py --config configs/iron_directorate/iron_directorate_line_infantry.json` | **2.5 s** — 5,916 verts, 4 materials, 5 actions |
| Render 8 directions | `render8.py` at 256², Cycles CPU, 32 samples | **9.9 s for all eight** |
| Review copy | `~/bin/pull-renders.sh` → `~/Pictures/Renders/longman/` | 8 files landed |

Evidence: `docs/evidence/longman_8dir_line_infantry_2026-11-28.jpg` (turnaround) and
`docs/evidence/longman_unit_vs_reference_2026-11-28.jpg` (ours beside the DoW2 marine).

**Trap paid for in this run:** `assets/materials/grimdark_materials.blend` references textures at
`//../pbr_textures/<material>/…`. Syncing `assets/materials` without `assets/pbr_textures` renders every
material **magenta** — the first render of this unit did exactly that. Sync both or expect missing textures.

**Honest quality verdict: the machine works, the model does not yet meet the bar.** The parametric
generator emits a block figure — floating domed pauldrons, no hands, a belt ring wider than the hips, legs
that do not meet the torso, no held weapon in most views. Against the reference (left of the comparison
image) it is not comparable. Measured against the DoW2 bar it also falls short on animation: **5 actions
generated (idle, walk, attack, hurt, die) against 9 required by `glb_contract.py` and 31 in the corpus.**

**What this proves and what it does not.** It proves the server can carry the entire production load —
generation, 8-direction rendering, review delivery — with the workstation switched off. It does not prove
the art is at the bar. The gap is the part library (`parametric_unit_generator.py` part construction and
proportions), not the pipeline, the hardware or the renderer.

### 2f.2 Why generated limbs fuse — measured, and the pre-flight check

**Measured 2026-11-28 on the generated line-infantry mesh:** `li_front.glb` (404,594 faces)
is **one connected shell — 404,558 of 404,594 faces in a single component**, with two
debris specks of 28 and 8 faces. The arms, the rifle and the torso are literally one
surface.

That is not a decimation or export defect. Image-to-3D reconstruction builds a single
implicit volume: when the concept art shows the arms overlapping the chest, no view
shows a gap, so the reconstruction fills the space and the limbs become part of the body.
Nothing downstream can separate what the source never separated.

**Consequence for the pipeline:** a unit generated from a concept drawn in a natural
pose (rifle across the chest, arms against the body) will always look "merged" at the
arms. Game studios avoid this by modelling in an A/T-pose for exactly this reason — it
is a modelling convention, not a stylistic choice.

**Ways out, in order of cost:**
1. Concept sheets for 3D must be drawn in an **A-pose with limbs clear of the body**
   (front/side/back consistent). Then the reconstruction has evidence of the gap.
2. Separate the parts after reconstruction (cut + solidify) — scriptable, but it is
   repair work.
3. Model the unit as parts (the `UNIT_KIT_METHODOLOGY.md` route).

**Pre-flight check before presenting a unit (add to the review ritual):**

```
blender -b --python islands.py -- <generated>.glb     # one shell => limbs will be fused
```

One dominant component means "expect merged limbs; do not present as final". More than
one component means the reconstruction kept parts separate.

**Not a bug, but it looked like one:** Blender's glTF *importer* adds an `Icosphere`
bone-display object when loading a skinned GLB. It is not in the file — parsing the GLB
JSON shows exactly one mesh (`geometry_0.001`). Judge exports by the JSON, not by what
the importer shows.

## 3. Models installed

| File | Size | Licence | Note |
|---|---|---|---|
| `v1-5-pruned-emaonly.safetensors` | 4.0 GB | CreativeML OpenRAIL-M | fastest drafts |
| `sd_xl_base_1.0.safetensors` | 6.5 GB | OpenRAIL++ | quality stills |
| `sd_xl_turbo_1.0_fp16.safetensors` | 6.5 GB | OpenRAIL++ (non-commercial terms apply to turbo) | 1–4 step generation |
| `RealESRGAN_x4plus.pth` | 64 MB | BSD-3 | upscaling |
| `BiRefNet-general` / `BiRefNet_lite` | 845 MB / 177 MB | MIT | matting (GPU-class workload) |

Disk headroom is the binding constraint: **~8 GB free on the models mount, ~9 GB on
the container root**. Adding FLUX (≈12 GB fp8) needs the extra SSD or a model cull.

## 4. How to use it

### 4.1 Human / GUI
Open `http://192.168.1.213:8188` on the LAN. The default workflow loads SDXL-turbo;
set steps 1–4, cfg 1.0.

### 4.2 Agent / API (the supported path)

Queue a graph on `POST /prompt`, poll `GET /history/<id>`, read files from
`/opt/comfyui/output` (or `GET /view?filename=…`). Minimal txt2img graph:

```python
graph = {
  "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_turbo_1.0_fp16.safetensors"}},
  "2": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["1", 1]}},
  "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
  "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
  "5": {"class_type": "KSampler", "inputs": {"seed": SEED, "steps": 4, "cfg": 1.0,
        "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
        "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
  "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
  "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "asset", "images": ["6", 0]}},
}
```

Working reference implementations on the box: `/opt/comfyui/bench.py` (timing),
`/opt/comfyui/gen.py` (prompt→image), `/opt/comfyui/test3.py` (upscale),
`/opt/comfyui/test4.py` (matte). Copy those rather than writing new clients.

**Always set a seed** and record it in the asset report — reproducibility is the
reason to use this box instead of a hosted model.

### 4.3 Recommended settings per job

| Job | Model | Steps | cfg | Sampler |
|---|---|---|---|---|
| Concept draft | SD 1.5 | 8 | 7.0 | euler |
| Concept final | SDXL-turbo | 4 | 1.0 | euler |
| Turnaround views | SDXL-turbo | 4 | 1.0 | euler, fixed seed per view |
| Tileable albedo | SD 1.5 | 8–12 | 7.0 | euler (then Blender for PBR) |
| Upscale | RealESRGAN x4 | — | — | — |
| Vectorise | VTracer | — | — | `filter_speckle 8`, `color_precision 5` |

## 5. Limits — read before planning work

1. **No GPU.** Everything is fp32 CPU on an Ivy Bridge-EP Xeon with **AVX but no
   AVX2 and no FMA** (`lscpu` verified). Peak measured throughput is ~197 GFLOP/s;
   that ceiling is why SDXL 1024² costs a minute per step.
2. **No native fp16 math.** `--force-fp16` does not speed anything up; keep fp32.
3. **The OpenVINO 2× shortcut is unavailable** — OpenVINO ≥2026.0 requires AVX2.
   `torch.compile` (`--fast`) is a no-op on this CPU (measured identical timing).
4. **Text in images is unreliable.** SD1.5/SDXL cannot spell. Do not ask for
   lettering; render text in Blender/engine instead, or accept gibberish.
5. **Matting: use `rembg`, not BiRefNet, on CPU.** Measured — `rembg` (u2net)
   completes a 512² cutout in **37 s** and a 1024² in **68 s**; the `BiRefNetRMBG`
   node exceeded **20 minutes at 256²** and 30 minutes at 1024² (runs at 1.0 core).
   BiRefNet is installed and correct, but it is a GPU workload — leave it disabled
   until a card is bound in. Note that u2net is a *salient object* model: on a
   landscape it removes the sky and keeps the ground, which is often not what an
   asset cutout needs. For deliberate "keep this subject" masks, mask in Blender or
   wait for the GPU. `rembg` prints harmless `pthread_setaffinity_np` warnings in
   this container — ignore them, the output is correct.
6. **The queue is serial.** One job at a time, no batching parallelism. Plan
   multi-asset runs as overnight jobs and queue them in one client.
7. **Do not `POST /interrupt` mid-job.** It leaves the executor wedged and later
   jobs hang (observed twice, cost ~40 min). Instead: `systemctl restart comfyui`.
8. **Disk is tight** — ~8 GB free on models, ~9 GB on root. Check before pulling a
   new checkpoint.
9. **Unprivileged container, root-owned install.** Two permission traps already
   fixed, do not undo them: `app/user` is a symlink to `/opt/comfyui/user`, and
   `app/models/RMBG` is a symlink to `/opt/comfyui/models/RMBG`. A fresh
   `git clone` of a node pack that writes into `app/` needs the same treatment.

## 6. When to use this vs the alternatives

| Need | Use | Why |
|---|---|---|
| Many variations of a concept, same seed base | **this box** | free, reproducible, unlimited |
| Consistent house style across an asset set | **this box + LoRA/ControlNet** | determinism a hosted model cannot give |
| Tileable albedo for PBR | **this box** | albedo only; normals/roughness derived in Blender |
| One-off hero concept, needs readable text | hosted model (Gemini) | instruction following + text rendering |
| Orthographic turnaround for 3D recon | either — verify consistency | hosted is better at exact views |
| Upscale a sprite sheet | **this box (RealESRGAN)** | local, free, batchable |
| Vectorise a logo/icon | **this box (VTracer)** | 8 s, MIT, scriptable |
| Anything in the final shipped asset | **Blender, not here** | see `docs/AI_GENERATION.md` |

The pipeline rule is unchanged: **nothing generated ships unmodified.** This box
produces source material; Blender is where it becomes a game asset.

## 7. Operations

```bash
# health
curl -s http://192.168.1.213:8188/system_stats | head -c 200
# queue state (running/pending)
curl -s http://192.168.1.213:8188/queue
# restart (preferred over /interrupt)
ssh comfyui "systemctl restart comfyui"
# logs
ssh comfyui "journalctl -u comfyui -n 50 --no-pager"
# what models are actually loaded/available
curl -s http://192.168.1.213:8188/object_info | python3 -c 'import json,sys;print(sorted(json.load(sys.stdin)))'
# pull an output to the workstation
ssh pve "pct pull 101 /opt/comfyui/output/<file> /tmp/<file>"
```

Resource limits: 12 cores / 24 GB / 8 GB swap, `onboot=1`. GPU passthrough lines
are pre-written and commented in `/etc/pve/lxc/101.conf` — see the `ml350p-gen8`
skill §13e for the exact enable sequence.

## 8. Cross-references

- `docs/AI_GENERATION.md` — the role of AI in the pipeline and why Blender owns the final asset.
- `docs/GEMINI_IMAGE_RESEARCH.md` — hosted-model findings and prompt technique.
- `docs/IMG23D.md` — image→3D route (Hunyuan3D / TripoSR) that consumes these images.
- `docs/RENDERING_STANDARDS.md` — what the renders must satisfy downstream.
