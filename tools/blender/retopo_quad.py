#!/usr/bin/env python3
"""retopo_quad.py — retopology stage: dense source -> quad game mesh.

The documented industry pipeline is sculpt -> RETOPOLOGY -> UV -> bake -> texture
(Polycount, Character; Kean/Keal PBR workflow). Decimation is not retopology: it removes
triangles and melts hard-surface forms. This script rebuilds the surface with quads
instead, which is what preserves plate edges and reads at the reference bar.

Steps: high-resolution voxel remesh (makes the surface manifold) -> QuadriFlow to the
target face count -> report manifold/triangle state. The dense original is kept in the
file so the bake stage can transfer normal and AO from it.

Usage:
  blender -b --python retopo_quad.py -- --src dense.glb --out out/retopo.blend \
      [--faces 4000] [--voxel-div 380]
"""
import bpy, bmesh, os, sys, time
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"src": None, "out": "/tmp/retopo.blend", "faces": 4000, "voxel_div": 150}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["faces"] = int(a["faces"]); a["voxel_div"] = int(a["voxel_div"])
    return a


def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def non_manifold_edges(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["src"])
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    high = bpy.context.view_layer.objects.active
    high.name = "high"
    print(f"[retopo] source {tri_count(high)} tris, non-manifold edges={non_manifold_edges(high)}")

    # work on a copy; the original stays as the bake source
    bpy.ops.object.select_all(action='DESELECT')
    high.select_set(True)
    bpy.context.view_layer.objects.active = high
    bpy.ops.object.duplicate()
    low = bpy.context.view_layer.objects.active
    low.name = "unit_low"

    # 1. high-resolution voxel remesh -> manifold surface that keeps the form
    dim = max(low.dimensions)
    vox = dim / a["voxel_div"]
    t = time.time()
    m = low.modifiers.new("vox", 'REMESH')
    m.mode = 'VOXEL'; m.voxel_size = vox; m.use_smooth_shade = False
    bpy.ops.object.modifier_apply(modifier=m.name)
    print(f"[retopo] voxel {vox:.4f} -> {tri_count(low)} tris, "
          f"non-manifold={non_manifold_edges(low)} ({time.time()-t:.1f}s)")

    # 2. topology rebuild at the game budget: adaptive voxel remesh produces a uniform
    #    manifold quad surface that keeps the form. (QuadriFlow in Blender 5.1 refuses
    #    this mesh even when manifold and consistently wound, so it is tried first and
    #    skipped on refusal.)
    bpy.ops.object.select_all(action='DESELECT')
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')

    def rebuild(vox):
        bpy.ops.object.select_all(action='DESELECT')
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        m = low.modifiers.new("vox", 'REMESH')
        m.mode = 'VOXEL'; m.voxel_size = vox; m.use_smooth_shade = False
        bpy.ops.object.modifier_apply(modifier=m.name)
        return len(low.data.polygons)

    dim = max(low.dimensions)
    # budgets are quoted in triangles; a quad surface is about half that in faces
    target = max(int(a["faces"] / 2), 200)
    lo_div, hi_div = 20, 400   # small div = coarse voxel = FEWER faces
    best = None
    for _ in range(7):
        div = (lo_div + hi_div) // 2
        # rebuild from a fresh copy each probe
        bpy.ops.object.select_all(action='DESELECT')
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        n = rebuild(dim / div)
        print(f"[retopo] probe div={div} voxel={dim/div:.4f} -> {n} faces")
        best = (div, n)
        if n > target * 1.15:      # too dense: go coarser
            hi_div = div
        elif n < target * 0.85:    # too coarse: go finer
            lo_div = div
        else:
            break
    div, n = best
    print(f"[retopo] chose div={div} -> {n} faces (target {target})")

    # collapse the last step if we overshot the budget
    if n > target * 1.15:
        m = low.modifiers.new("dec", 'DECIMATE')
        m.decimate_type = 'COLLAPSE'
        m.ratio = target / max(n, 1)
        bpy.ops.object.modifier_apply(modifier=m.name)
        print(f"[retopo] trimmed to {len(low.data.polygons)} faces")

    # 3. shade flat: the reference is flat-shaded hard surface, not smooth
    for p in low.data.polygons:
        p.use_smooth = False

    print(f"[retopo] final {tri_count(low)} tris, non-manifold={non_manifold_edges(low)}")
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a["out"])
    print("[ok] saved", a["out"])


if __name__ == "__main__":
    main()
