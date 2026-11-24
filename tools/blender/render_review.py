#!/usr/bin/env python3
"""render_review.py — THE review render for a mesh on this box. Use this, do not write another.

Why it exists: there were four overlapping preview paths (`ortho_proof.py`, `preview_unit_materials.py`,
`inspect_mesh.py --render`, `preview_model.py` which is interactive only) and no statement of which one is
the review standard, so every session improvised — including two failures on 2026-11-24 from guessing
(`BLENDER_EEVEE_NEXT` does not exist in this 5.1 build; background runs die on a broken addon PIL without
`LD_LIBRARY_PATH`). This is the one path. Protocol and measured costs: `docs/RENDER_PROTOCOL.md`.

What it does: imports a GLB, frames it from its own bounding box, lights it three-point, and renders the
views asked for — clay by default so form and silhouette are judged, `--material` to keep imported
materials. It prints a JSON summary with per-view timing so the cost of the next job is known, not assumed.

Usage (always through the guarded launcher, which enforces the VRAM floor):
  tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \\
      --glb output/sheets/<unit>/front.glb --out output/sheets/<unit>/review

  # textured, for a material judgement rather than a form judgement
  tools/blender_run.sh --job render -- -b -P tools/blender/render_review.py -- \\
      --glb <mesh>.glb --out <dir> --material

Output: <out>/review_{front,side,back,top}.png + <out>/review.json
Exit 0 only when every requested view was written.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

VIEWS = {
    'front': (0, -1, 0.08),
    'side': (1, -0.06, 0.08),
    'back': (0, 1, 0.08),
    'top': (0.02, -0.2, 1),
    'three_quarter': (0.75, -0.75, 0.35),
}


def engine_id() -> str:
    """EEVEE's identifier moved between releases; ask Blender instead of hard-coding it."""
    items = bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items.keys()
    for candidate in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        if candidate in items:
            return candidate
    return 'CYCLES'


def bounds(objs) -> tuple[Vector, Vector]:
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            mn = Vector(map(min, mn, w))
            mx = Vector(map(max, mx, w))
    return mn, mx


def main() -> int:
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--glb', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--views', default='front,side,back,three_quarter')
    ap.add_argument('--size', type=int, default=700, help='pixels per view; the review never needs more')
    ap.add_argument('--material', action='store_true', help='keep imported materials instead of clay')
    ap.add_argument('--engine', default='auto', choices=['auto', 'eevee', 'cycles'])
    ap.add_argument('--samples', type=int, default=16)
    a = ap.parse_args(argv)

    if not a.glb.exists():
        sys.exit(f'no such GLB: {a.glb}')
    a.out.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(a.glb))
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    if not objs:
        sys.exit(f'no mesh in {a.glb}')
    mn, mx = bounds(objs)
    ctr = (mn + mx) / 2
    size = max((mx - mn))
    summary = {'glb': str(a.glb), 'views': {}, 'objects': len(objs),
               'bounds': [round(v, 3) for v in (mx - mn)],
               'up_axis_extent': round((mx - mn)[1], 3)}

    if not a.material:
        clay = bpy.data.materials.new('review_clay')
        clay.use_nodes = True
        bsdf = clay.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Base Color'].default_value = (0.42, 0.44, 0.47, 1)
        bsdf.inputs['Roughness'].default_value = 0.55
        for o in objs:
            o.data.materials.clear()
            o.data.materials.append(clay)

    scene = bpy.context.scene
    scene.render.engine = engine_id() if a.engine == 'auto' else (
        engine_id() if a.engine == 'eevee' else 'CYCLES')
    if scene.render.engine == 'CYCLES':
        scene.cycles.samples = a.samples
    else:
        try:
            scene.eevee.taa_render_samples = a.samples
        except Exception:
            pass
    scene.render.resolution_x = scene.render.resolution_y = a.size
    scene.render.film_transparent = False
    summary['engine'] = scene.render.engine

    world = bpy.data.worlds.new('review_world')
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs[0].default_value = (0.05, 0.05, 0.06, 1)
    bg.inputs[1].default_value = 0.6
    scene.world = world

    for name, energy, offset in (('key', 900, (2.2, -2.4, 2.6)), ('rim', 500, (-2.6, 1.6, 1.8))):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
        light.data.energy = energy
        light.data.size = 4
        light.location = ctr + Vector(offset)
        scene.collection.objects.link(light)
        light.rotation_mode = 'QUATERNION'
        light.rotation_quaternion = (ctr - light.location).to_track_quat('-Z', 'Y')

    cam = bpy.data.objects.new('review_cam', bpy.data.cameras.new('review_cam'))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = size * 1.15
    scene.collection.objects.link(cam)
    scene.camera = cam

    t_all = time.time()
    for view in [v.strip() for v in a.views.split(',') if v.strip()]:
        if view not in VIEWS:
            sys.exit(f'unknown view {view}; pick from {sorted(VIEWS)}')
        t0 = time.time()
        cam.location = ctr + Vector(VIEWS[view]).normalized() * size * 3
        cam.rotation_mode = 'QUATERNION'
        cam.rotation_quaternion = (ctr - cam.location).to_track_quat('-Z', 'Y')
        path = a.out / f'review_{view}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        summary['views'][view] = {'file': str(path), 'seconds': round(time.time() - t0, 1)}
        print(f'[review] {view} -> {path} ({summary["views"][view]["seconds"]}s)', flush=True)

    summary['total_seconds'] = round(time.time() - t_all, 1)
    (a.out / 'review.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))

    missing = [v for v in summary['views'] if not Path(summary['views'][v]['file']).exists()]
    return 0 if not missing else 1


if __name__ == '__main__':
    sys.exit(main())
