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

## 2c. TRELLIS 2 (image→3D) — installed and running, OOM on 8 GB VRAM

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

**The blocker: VRAM.** Every run fails at `Trellis2DecodeLatents` with
`Allocation ... 5.57 GiB allocated, 833 MiB requested` against a 7.67 GiB device
limit. Reproduced with the FP8 model, `low_vram`, tiled decoder, decode resolution
256/512, the other ComfyUI instance stopped, and 6.2 GiB free. The 4B decoder simply
wants ~6.5 GiB peak; an 8 GB card with a desktop session cannot supply it.

**So:** TRELLIS 2 is ready and waiting on a 12 GB+ card, or on a run where the
desktop yields (Chrome closed, no compositor load). Do not plan 3D work around it
until a mesh has actually been exported and inspected.

**Helper built for it:** `~/bin/ui2api_defaults.py` converts a ComfyUI *UI* workflow
into API format using `object_info` defaults (the positional-widget conversion in the
older `ui2api.py` misaligns on seed controls). Needed to drive example workflows
headlessly.

## 2d. GPU job queue with an idle gate (renders only when the GPU is free)

The workstation GPU is shared with the owner's gaming. Renders must therefore wait
rather than compete. `~/bin/gpu-queue.py` (systemd user unit `gpu-queue.service`,
HTTP on **:8190**) is that gate:

- **Submit** `POST /job` with a JSON body; the job is spooled, not started.
- **Gate**: a job starts only when the GPU is effectively idle — no compute process
  outside the allowlist, GPU utilisation not sustained above 60 %, VRAM under
  6500 MiB. **Chrome is deliberately allowlisted** so video can play during renders;
  so are the desktop shell, Discord, VS Code and terminals.
- **Hold**: anything else (a game, another CUDA job, a training run) leaves the job
  `pending` — nothing is dropped and nothing stutters.
- **Execute**: `type: comfy` posts a graph to a ComfyUI instance; `type: shell` runs
  any command (Blender `--background`, a TRELLIS script, a Python tool).
- **Review copy**: finished files are copied to
  `~/Pictures/Renders/gpu-queue/<job-id>/` automatically.

```bash
# submit a Blender background render
curl -s -X POST localhost:8190/job -d '{"type":"shell",
  "cmd":["blender","-b","unit.blend","-o","//out/frame_","-f","1"],"timeout":3600}'
# watch the gate and the queue
curl -s localhost:8190/status
curl -s localhost:8190/job/<id>
```

Config: `~/.config/gpu-queue/config.json` (allowlist, thresholds, review path,
optional rsync archive target). Behaviour is logged to the unit's journal.

**Verified 2026-11-27**: a 20-step SDXL job ran through the queue in 16.9 s and
landed in the review folder; a second job submitted while a CUDA stress load held
the GPU stayed `pending` with reason `gpu util 100% sustained`, then executed when
the load ended.

## 2e. Review folder — ~/Pictures/Renders

Renders are mirrored to the workstation for human review, one folder per source:

| Path | Contents |
|---|---|
| `~/Pictures/Renders/longman/` | everything in CT 101 `/opt/comfyui/output` |
| `~/Pictures/Renders/workstation/` | everything in `~/ComfyUI/output` |
| `~/Pictures/Renders/gpu-queue/<job-id>/` | per-job output from the GPU queue |

Maintained by `~/bin/pull-renders.sh` on a 5-minute systemd user timer
(`pull-renders.timer`). It is **non-destructive**: an existing file is never
overwritten — a re-render of the same name lands as `name.1.png` — and files are
compared by content before being skipped. Log: `~/.local/state/pull-renders.log`.

## 2e. Review folder — ~/Pictures/Renders

Renders are mirrored to the workstation for human review, one folder per source:

| Path | Contents |
|---|---|
| `~/Pictures/Renders/longman/` | everything in CT 101 `/opt/comfyui/output` |
| `~/Pictures/Renders/workstation/` | everything in `~/ComfyUI/output` |
| `~/Pictures/Renders/gpu-queue/<job-id>/` | per-job output from the GPU queue |

Maintained by `~/bin/pull-renders.sh` on a 5-minute systemd user timer
(`pull-renders.timer`). It is **non-destructive**: an existing file is never
overwritten — a re-render of the same name lands as `name.1.png` — and files are
compared by content before being skipped. Log: `~/.local/state/pull-renders.log`.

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
