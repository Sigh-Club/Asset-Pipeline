#!/usr/bin/env python3
"""paint_split.py — Hunyuan3D-Paint in separate passes, so it fits an 8 GB card.

Why: the PBR texture model OOMs on this card **while loading its weights** (docs/ASSEMBLY_MODEL.md §10),
so lowering resolution never helped. Offload does not help either — this pipeline mixes devices when the
renderer and the diffusion net are not both on CUDA, and CPU-resident dies in the CUDA-only renderer.

The fix is stage splitting: run each component in its own process so the peak is ONE component (~3-4 GB)
instead of their sum (6+ GB). This is how a model larger than the card is run in production.

Stages (run them in order; each is a separate process and exits before the next):

  render    renderer only  -> multiview normal/position maps + camera selection  (npz)
  diffuse   diffusion only -> generated albedo/MR views                          (pngs)
  bake      super-res + renderer -> UV bake, inpaint, export                     (obj/glb)

Usage:
  paint_split.py render  --mesh M.glb --image ref.png --work DIR
  paint_split.py diffuse --image ref.png --work DIR
  paint_split.py bake    --work DIR --out OUT.glb

  # or all three, each in its own process:
  paint_split.py all --mesh M.glb --image ref.png --work DIR --out OUT.glb

Every stage writes into --work and refuses to run if its inputs are missing, so a failed stage is visible
rather than silently producing a black texture.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ORIG_CWD = Path.cwd()
ROOT = Path(__file__).resolve().parent
REPO = ROOT / 'Hunyuan3D-2.1'
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / 'hy3dpaint'))
os.chdir(REPO)

# expandable_segments fails to map when the pool is nearly full on this card; a split cap fragments less
os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'max_split_size_mb:256,garbage_collection_threshold:0.8')


def log(m: str) -> None:
    print(f'[paint_split] {m}', flush=True)


def _shims() -> None:
    """bpy (no cp312 wheel) and the torchvision API basicsr expects."""
    import types
    if 'bpy' not in sys.modules:
        stub = types.ModuleType('bpy')
        stub.data = types.SimpleNamespace(scenes={}, objects={})
        stub.context = types.SimpleNamespace(window=None, scene=None, view_layer=None)
        stub.ops = types.SimpleNamespace()
        stub.app = types.SimpleNamespace(version_string='shim')
        sys.modules['bpy'] = stub
    try:
        import torchvision.transforms.functional as _F
        sys.modules.setdefault('torchvision.transforms.functional_tensor', _F)
    except Exception:
        pass


_shims()

import torch  # noqa: E402


def build(stages: set, res: int, render_size: int, texture_size: int, views: int):
    """Pipeline with only the components this stage needs resident."""
    import textureGenPipeline as tgp

    class SplitPipeline(tgp.Hunyuan3DPaintPipeline):
        def load_models(self):
            torch.cuda.empty_cache()
            if 'super' in stages:
                self.models['super_model'] = tgp.imageSuperNet(self.config)
            if 'diff' in stages:
                self.models['multiview_model'] = tgp.multiviewDiffusionNet(self.config)
                # The diffusion net alone needs ~6.3 GB fp16; this card has ~6.2 free. With the
                # renderer absent from this process there is no device conflict, so offload can
                # stream the submodels and fit. Model-level offload is used, not sequential:
                # sequential trips over meta-device params in this custom pipeline
                # ("META device type not an accelerator", measured 2026-11-24).
                # 'none' must mean NO offload. The original else-branch applied
                # enable_model_cpu_offload for any non-'seq' value, including 'none', which
                # silently moved the whole pipeline to CPU and caused every device mismatch
                # chased on 2026-11-24.
                mode = os.environ.get('PAINT_OFFLOAD', 'none')
                if mode in ('seq', 'model'):
                    try:
                        pl = self.models['multiview_model'].pipeline
                        if mode == 'seq':
                            pl.enable_sequential_cpu_offload(gpu_id=0)
                        else:
                            pl.enable_model_cpu_offload(device='cuda')
                        log(f'{mode}-level CPU offload enabled')
                    except Exception as e:
                        log(f'offload failed: {type(e).__name__}: {str(e)[:100]}')
                else:
                    log('offload disabled (weights stay where they were loaded)')
            log(f'loaded: {sorted(self.models)}')

    cfg = tgp.Hunyuan3DPaintConfig(max_num_view=views, resolution=res)
    cfg.render_size = render_size
    cfg.texture_size = texture_size
    # The diffusion constructor moves the whole net to CUDA as it loads, which OOMs before any
    # offload hook can be installed. Load it to CPU, then let sequential offload stream the
    # submodules to the GPU one at a time. This is safe only because the renderer is not in
    # this process (that mix was what broke the monolithic attempt).
    # PAINT_DEVICE overrides: 'cuda' loads weights straight to the GPU (fits only if the
    # allocator can grow, hence expandable_segments); 'cpu' loads to RAM and needs offload.
    cfg.device = os.environ.get('PAINT_DEVICE') or ('cpu' if stages == {'diff'} else 'cuda')
    log(f'config device={cfg.device} (PAINT_DEVICE={os.environ.get("PAINT_DEVICE")!r})')
    pipe = SplitPipeline(cfg)
    try:
        log(f'after build, unet device={next(pipe.models["multiview_model"].pipeline.unet.parameters()).device} '
            f'| gpu allocated={torch.cuda.memory_allocated()/2**30:.2f} GiB')
        try:
            d = pipe.models['multiview_model'].dino_v2
            log(f'dino device={next(d.parameters()).device}' if hasattr(d, 'parameters') else 'dino stubbed')
        except Exception as e:
            log(f'dino probe: {type(e).__name__}')
    except Exception as e:
        log(f'device probe failed: {type(e).__name__}')
    return pipe


def need(paths: list, stage: str) -> None:
    missing = [str(p) for p in paths if not Path(p).exists()]
    if missing:
        raise SystemExit(f'{stage}: missing input(s): {missing} — run the earlier stage first')


def prepare_mesh(mesh: str, work: Path) -> Path:
    """Remesh + UV wrap, exactly as the pipeline's __call__ does, saved for later stages."""
    import trimesh
    from utils.simplify_mesh_utils import remesh_mesh
    from utils.uvwrap_utils import mesh_uv_wrap
    out = work / 'white_mesh_remesh.obj'
    if not out.exists():
        remesh_mesh(str(mesh), str(out))
        log(f'remeshed -> {out}')
    return out


def stage_render(a) -> int:
    import numpy as np
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    mesh_path = prepare_mesh(a.mesh, work)

    pipe = build(set(), a.res, a.render, a.texture, a.views)   # renderer only
    import trimesh
    from utils.uvwrap_utils import mesh_uv_wrap
    mesh = mesh_uv_wrap(trimesh.load(str(mesh_path)))
    pipe.render.load_mesh(mesh=mesh)
    log(f'mesh loaded: {len(mesh.vertices)} verts')

    elevs, azims, weights = pipe.view_processor.bake_view_selection(
        pipe.config.candidate_camera_elevs, pipe.config.candidate_camera_azims,
        pipe.config.candidate_view_weights, pipe.config.max_selected_view_num)
    normal = pipe.view_processor.render_normal_multiview(elevs, azims, use_abs_coor=True)
    position = pipe.view_processor.render_position_multiview(elevs, azims)
    log(f'rendered {len(normal)} normal + {len(position)} position maps')

    # The multiview model consumes control maps as PIL images (it calls .resize/.mode on them),
    # so save PNGs — handing it tensors fails inside forward_one.
    import numpy as _np
    from PIL import Image as _Image

    def as_pil(t):
        if hasattr(t, 'save'):
            return t
        arr = t.detach().cpu().numpy() if torch.is_tensor(t) else _np.asarray(t)
        if arr.ndim == 3 and arr.shape[0] in (1, 3, 4):
            arr = _np.transpose(arr, (1, 2, 0))
        if arr.dtype != _np.uint8:
            arr = _np.clip(arr * (255.0 if arr.max() <= 1.0 else 1.0), 0, 255).astype(_np.uint8)
        if arr.shape[-1] == 1:
            arr = arr[..., 0]
        return _Image.fromarray(arr)

    for i, t in enumerate(normal):
        as_pil(t).save(work / f'normal_{i:02d}.png')
    for i, t in enumerate(position):
        as_pil(t).save(work / f'position_{i:02d}.png')

    def np_(t):
        return t.detach().cpu().numpy() if torch.is_tensor(t) else _np.asarray(t)

    np.savez_compressed(work / 'cameras.npz', elevs=np_(elevs), azims=np_(azims),
                        weights=np_(weights), count=len(normal))
    (work / 'meta.json').write_text(json.dumps({'res': a.res, 'render': a.render,
                                                'texture': a.texture, 'views': len(normal)}))
    log(f'saved {work / "maps.npz"}')
    return 0


def stage_diffuse(a) -> int:
    import numpy as np
    from PIL import Image
    work = Path(a.work)
    need([work / 'cameras.npz'], 'diffuse')
    meta = json.loads((work / 'meta.json').read_text())

    pipe = build({'diff'}, a.res, a.render, a.texture, a.views)   # diffusion net only
    net = pipe.models['multiview_model']

    # --- staged weight placement: the hack that makes this fit -------------------
    # The full net is 6.56 GiB (unet 3.65 + dino_v2 2.12 + text_encoder 0.63 + vae 0.16) against
    # ~6.2 GiB available. But dino_v2 only encodes the REFERENCE IMAGE once and the result is
    # reused for every view, so it never needs to be resident during sampling. Compute its
    # features, evict the 2.12 GiB module, and stub the call. Peak drops to ~4.5 GiB.
    style_img = Image.open(a.image)
    if style_img.mode == 'RGBA':
        bg = Image.new('RGB', style_img.size, (255, 255, 255))
        bg.paste(style_img, mask=style_img.getchannel('A'))
        style_img = bg
    style_img = style_img.convert('RGB').resize((512, 512))

    # with PAINT_DEVICE=cuda the vendored patch already keeps dino on CPU, so the manual
    # eviction dance below is only needed for the CPU-pipeline path
    target_dev = 'cpu' if os.environ.get('PAINT_PIPELINE', 'cuda') == 'cpu' else 'cuda'
    if os.environ.get('PAINT_DEVICE') != 'cuda' and getattr(net, 'dino_v2', None) is not None:
        try:
            # the cached features must live on the SAME device the unet runs on, or the forward
            # dies with "weight is on cuda:0 ... other tensors on cpu"
            net.dino_v2 = net.dino_v2.to(target_dev)
            feat = net.dino_v2(style_img)
            net.dino_v2 = (lambda f: (lambda *args, **kwargs: f))(feat)
            torch.cuda.empty_cache()
            gc.collect()
            log(f'dino_v2 evicted after caching features '
                f'(freed ~2.1 GiB; GPU now {torch.cuda.memory_allocated()/2**30:.2f} GiB)')
        except Exception as e:
            log(f'dino precompute failed ({type(e).__name__}: {str(e)[:90]}); leaving it resident')

    # Activation budget: at 512 px with 6 views the forward needs ~1.6 GiB on top of the
    # weights. Attention slicing and VAE tiling trade time for memory, which is exactly the
    # trade this card demands.
    # attention slicing is OFF: this pipeline ships a custom attention processor that expects
    # rank-3 hidden states, and slicing re-shapes them ("too many values to unpack").
    # OFF by default: diffusers' tiling/slicing wrappers replace conv weights on first use,
    # which left vae.encoder.conv_in.weight on cuda while the input was on cpu (same module id,
    # parameters() reporting cpu). Set PAINT_VAE_TILING=1 to re-enable.
    vae_wrappers = () if not os.environ.get('PAINT_VAE_TILING') else (
        ('enable_vae_slicing', net.pipeline),
        ('enable_vae_tiling', getattr(net.pipeline, 'vae', None)))
    for fn_name, target in vae_wrappers:
        fn = getattr(target, fn_name, None)
        if fn is None:
            continue
        try:
            fn()
            log(f'{fn_name} enabled')
        except Exception as e:
            log(f'{fn_name} unavailable: {type(e).__name__}')

    # Device policy, explicit:
    #   PAINT_DEVICE=cuda   weights were loaded straight to the GPU (the vendored patch keeps
    #                       dino on CPU), so nothing needs moving and nothing needs evicting.
    #   PAINT_PIPELINE=cpu  run on CPU (slow, correct, no renderer in this process).
    #   otherwise           weights are in RAM: move the components to cuda explicitly.
    already_cuda = os.environ.get('PAINT_DEVICE') == 'cuda'
    want_cpu = os.environ.get('PAINT_PIPELINE') == 'cpu'
    if already_cuda:
        log(f'weights already on cuda: {torch.cuda.memory_allocated()/2**30:.2f} GiB allocated')
    elif want_cpu:
        log('CPU mode: pipeline stays in system RAM (slow, correct)')
    else:
        moved = []
        for attr in ('unet', 'vae', 'text_encoder', 'image_encoder', 'safety_checker'):
            mod = getattr(net.pipeline, attr, None)
            if mod is not None and hasattr(mod, 'to'):
                try:
                    mod.to('cuda')
                    moved.append(attr)
                except Exception as e:
                    log(f'could not move {attr}: {type(e).__name__}')
        net.pipeline = net.pipeline.to('cuda')
        net.device = 'cuda'
        log(f'moved to cuda: {moved}; {torch.cuda.memory_allocated()/2**30:.2f} GiB allocated')

    # OFF by default: diffusers' tiling/slicing wrappers replace conv weights on first use,
    # which left vae.encoder.conv_in.weight on cuda while the input was on cpu (same module id,
    # parameters() reporting cpu). Set PAINT_VAE_TILING=1 to re-enable.
    vae_wrappers = () if not os.environ.get('PAINT_VAE_TILING') else (
        ('enable_vae_slicing', net.pipeline),
        ('enable_vae_tiling', getattr(net.pipeline, 'vae', None)))
    for fn_name, target in vae_wrappers:
        fn = getattr(target, fn_name, None)
        if fn is None:
            continue
        try:
            fn()
            log(f'{fn_name} enabled')
        except Exception as e:
            log(f'{fn_name} unavailable: {type(e).__name__}')

    avail = int(np.load(work / 'cameras.npz')['count'])
    count = min(avail, a.views)   # honour the requested view count: activations scale with it
    normal = [Image.open(work / f'normal_{i:02d}.png').convert('RGB') for i in range(count)]
    position = [Image.open(work / f'position_{i:02d}.png').convert('RGB') for i in range(count)]
    log(f'loaded {count} of {avail} normal/position map pairs (views={a.views})')

    style = [style_img]

    # Force every component onto the UNet's device. The custom pipeline leaves some of them
    # where they were loaded (text_encoder stayed on cpu in GPU mode), and a single stray
    # component is enough to fail the forward with a device mismatch.
    try:
        dev = next(net.pipeline.unet.parameters()).device
        for nm in ('vae', 'text_encoder', 'image_encoder', 'safety_checker'):
            m = getattr(net.pipeline, nm, None)
            if m is None or not hasattr(m, 'to'):
                continue
            try:
                cur = next(m.parameters()).device
            except StopIteration:
                continue
            # only move when it is actually somewhere else: .to() on an already-placed module
            # still reallocates and OOMs a card that is already full (measured 2026-11-24)
            if cur != dev:
                m.to(dev)
                log(f'moved {nm} {cur} -> {dev}')
        if getattr(net, 'dino_v2', None) is not None and hasattr(net.dino_v2, 'to'):
            net.dino_v2.to(dev)
        torch.cuda.empty_cache() if dev.type == 'cuda' else None
        log(f'all components forced to {dev}')
    except Exception as e:
        log(f'device alignment failed: {type(e).__name__}: {str(e)[:90]}')

    for nm in ('unet', 'vae', 'text_encoder'):
        m = getattr(net.pipeline, nm, None)
        if m is not None:
            try:
                log(f'{nm} device: {next(m.parameters()).device}')
            except Exception:
                pass
    log(f'control map device check: normal[0]={getattr(normal[0], "device", "PIL")}')
    # name the offending module rather than guessing at devices
    hook_targets = []
    for label in ('unet', 'vae', 'image_encoder'):
        mod = getattr(net.pipeline, label, None)
        if mod is not None and hasattr(mod, 'named_modules'):
            hook_targets.append((label, mod))
    if hasattr(net, 'dino_v2') and hasattr(net.dino_v2, 'named_modules'):
        hook_targets.append(('dino', net.dino_v2))
    for label, root in hook_targets:
      for name, m in root.named_modules():
        if isinstance(m, torch.nn.Conv2d):
            def _hook(mod, inp, _n=f'{label}.{name}'):
                try:
                    if inp and torch.is_tensor(inp[0]) and mod.weight.device != inp[0].device:
                        log(f'MISMATCH {_n}: weight={mod.weight.device} input={inp[0].device} '
                            f'mod_id={id(mod)}')
                except Exception:
                    pass
            m.register_forward_pre_hook(_hook)

    # diffusers' VAE slicing/tiling wrappers move the VAE to _execution_device on first use,
    # which put vae.encoder.conv_in on cuda while the input stayed on cpu (named by the hook).
    # Force it back right before the call, after every wrapper has had its say.
    try:
        dev = next(net.pipeline.unet.parameters()).device
        net.pipeline.vae.to(dev)
        net.pipeline.text_encoder.to(dev)
        log(f'vae/text_encoder pinned to {dev} before forward; '
            f'vae param dev={next(net.pipeline.vae.parameters()).device} '
            f'conv_in id={id(net.pipeline.vae.encoder.conv_in)}')
    except Exception as e:
        log(f'pin failed: {type(e).__name__}: {str(e)[:80]}')

    # release reserved-but-unallocated blocks: only 4.48 GiB is actually in use, but the
    # allocator was holding ~7.2 GiB reserved, so a 12 MB request failed with 88 MB "free"
    torch.cuda.empty_cache()
    log(f'pre-forward: allocated={torch.cuda.memory_allocated()/2**30:.2f} GiB '
        f'reserved={torch.cuda.memory_reserved()/2**30:.2f} GiB')

    out = pipe.models['multiview_model'](style, normal + position, prompt='high quality',
                                        custom_view_size=pipe.config.resolution, resize_input=True)
    for kind in ('albedo', 'mr'):
        for i, im in enumerate(out[kind]):
            p = work / f'{kind}_{i:02d}.png'
            im.save(p)
            log(f'saved {p.name}')
    (work / 'diffuse.json').write_text(json.dumps({'count': len(out['albedo'])}))
    return 0


def stage_bake(a) -> int:
    import numpy as np
    from PIL import Image
    work = Path(a.work)
    need([work / 'cameras.npz', work / 'diffuse.json'], 'bake')
    meta = json.loads((work / 'meta.json').read_text())
    count = json.loads((work / 'diffuse.json').read_text())['count']

    pipe = build({'super'}, a.res, a.render, a.texture, a.views)   # super-res only
    import trimesh
    from utils.uvwrap_utils import mesh_uv_wrap
    mesh = mesh_uv_wrap(trimesh.load(str(work / 'white_mesh_remesh.obj')))
    pipe.render.load_mesh(mesh=mesh)

    d = np.load(work / 'cameras.npz')
    elevs = [torch.from_numpy(x).float().to(pipe.config.device) for x in d['elevs']]
    azims = [torch.from_numpy(x).float().to(pipe.config.device) for x in d['azims']]
    weights = torch.from_numpy(d['weights']).float().to(pipe.config.device)

    enhance = {'albedo': [], 'mr': []}
    for i in range(count):
        for kind in ('albedo', 'mr'):
            im = Image.open(work / f'{kind}_{i:02d}.png').convert('RGB')
            im = pipe.models['super_model'](im)
            im = im.resize((pipe.config.render_size, pipe.config.render_size))
            enhance[kind].append(im)
    log(f'enhanced {count} views')

    texture, mask = pipe.view_processor.bake_from_multiview(enhance['albedo'], elevs, azims, weights)
    mask_np = (mask.squeeze(-1).cpu().numpy() * 255).astype(np.uint8)
    texture_mr, mask_mr = pipe.view_processor.bake_from_multiview(enhance['mr'], elevs, azims, weights)
    mask_mr_np = (mask_mr.squeeze(-1).cpu().numpy() * 255).astype(np.uint8)

    texture = pipe.view_processor.texture_inpaint(texture, mask_np)
    pipe.render.set_texture(texture, force_set=True)
    texture_mr = pipe.view_processor.texture_inpaint(texture_mr, mask_mr_np)
    pipe.render.set_texture_mr(texture_mr)

    obj_out = work / 'textured_mesh.obj'
    pipe.render.save_mesh(str(obj_out), downsample=True)
    glb_out = Path(a.out).resolve() if a.out else (work / 'textured_mesh.glb')
    from DifferentiableRenderer.mesh_utils import convert_obj_to_glb
    convert_obj_to_glb(str(obj_out), str(glb_out))
    log(f'wrote {glb_out} ({glb_out.stat().st_size / 1e6:.1f} MB)')
    return 0


STAGES = {'render': stage_render, 'diffuse': stage_diffuse, 'bake': stage_bake}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=[*STAGES, 'all'])
    ap.add_argument('--mesh')
    ap.add_argument('--image')
    ap.add_argument('--work', required=True)
    ap.add_argument('--out')
    ap.add_argument('--res', type=int, default=512)
    ap.add_argument('--render', type=int, default=1024)
    ap.add_argument('--texture', type=int, default=2048)
    ap.add_argument('--views', type=int, default=6)
    a = ap.parse_args()

    for attr in ('mesh', 'image', 'out'):
        v = getattr(a, attr)
        if v:
            setattr(a, attr, str((ORIG_CWD / v).resolve()))
    a.work = str((ORIG_CWD / a.work).resolve())

    if a.stage == 'all':
        for st in ('render', 'diffuse', 'bake'):
            cmd = [sys.executable, __file__, st, '--work', a.work,
                   '--res', str(a.res), '--render', str(a.render),
                   '--texture', str(a.texture), '--views', str(a.views)]
            if a.mesh:
                cmd += ['--mesh', a.mesh]
            if a.image:
                cmd += ['--image', a.image]
            if a.out:
                cmd += ['--out', a.out]
            log(f'--- stage {st} (separate process) ---')
            r = subprocess.run(cmd)
            if r.returncode != 0:
                log(f'stage {st} FAILED (exit {r.returncode})')
                return r.returncode
        return 0

    t0 = time.time()
    rc = STAGES[a.stage](a)
    log(f'stage {a.stage} done in {time.time() - t0:.0f}s')
    return rc


sys.exit(main())
