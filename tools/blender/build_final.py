#!/usr/bin/env python3
"""build_final.py — per-part decimation and proportion correction on the high-poly.

Two of the four remaining defects are mesh-side:

  * uniform decimation starves the rifle and the arms: a small surface area gets a
    proportional share of the budget and collapses. Budget is allocated per part instead.
  * the sculpt's proportions are the sculpt's, not the sheet's: arms 1.31x too wide, waist
    0.68x too narrow. Corrected by region-limited horizontal scaling, then measured.

  blender -b --python build_final.py -- --high high.glb --out unit.glb [--tris 20000]
"""
import bpy, bmesh, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# share of the budget per part. Arms carry the rifle, so they get more than the torso's
# per-triangle worth.
SHARE = {
    "torso": 0.20, "head": 0.11, "arm_l": 0.17, "arm_r": 0.17, "pelvis": 0.05,
    "thigh_l": 0.06, "thigh_r": 0.06, "shin_l": 0.04, "shin_r": 0.04,
    "foot_l": 0.03, "foot_r": 0.03, "misc": 0.04,
}
ARM_NARROW = 0.82      # arms are 1.31x too wide; pull them in
WAIST_WIDEN = 1.35     # waist is 0.68x; push it out


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"high": None, "out": "/tmp/unit.glb", "tris": "20000"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    target = int(a["tris"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["high"])
    ms = [o for o in bpy.context.scene.objects
          if o.type == 'MESH' and not o.name.startswith("Icosphere")]

    # weld first: unwelded triangle soup destroys connectivity on decimation
    for o in ms:
        bm = bmesh.new(); bm.from_mesh(o.data)
        n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.to_mesh(o.data); bm.free()
        if n0 != len(o.data.vertices):
            print(f"[final] welded {o.name}: {n0} -> {len(o.data.vertices)}")

    for o in ms:
        key = next((k for k in SHARE if k in o.name.lower()), None)
        share = SHARE.get(key, 1.0 / max(len(ms), 1))
        cur = sum(len(p.vertices) - 2 for p in o.data.polygons)
        want = int(target * share)
        if cur > want:
            bpy.ops.object.select_all(action='DESELECT')
            o.select_set(True); bpy.context.view_layer.objects.active = o
            d = o.modifiers.new("dec", 'DECIMATE')
            d.ratio = want / max(cur, 1)
            bpy.ops.object.modifier_apply(modifier=d.name)
        now = sum(len(p.vertices) - 2 for p in o.data.polygons)
        print(f"[final] {o.name:12s} {cur:7d} -> {now:5d} tris (share {share:.2f})")

    # proportion correction: arms in, waist out, measured in the body's own frame
    allpts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
    zlo = min(p.z for p in allpts); zhi = max(p.z for p in allpts)
    H = max(zhi - zlo, 1e-6)
    cx = sum(p.x for p in allpts) / len(allpts)
    moved = 0
    for o in ms:
        mw = o.matrix_world
        inv = mw.inverted()
        for v in o.data.vertices:
            p = mw @ v.co
            zf = (p.z - zlo) / H
            xr = (p.x - cx) / H
            k = 1.0
            # the first rule caught the legs too, which made every band below the waist
            # 0.62-0.85 of the sheet. Arms only: far from centre AND above the hip.
            if abs(xr) > 0.16 and zf > 0.52:
                k = ARM_NARROW
            elif 0.44 <= zf <= 0.62:
                k = WAIST_WIDEN
            if k != 1.0:
                p.x = cx + (p.x - cx) * k
                v.co = inv @ p
                moved += 1
        o.data.update()
    print(f"[final] proportion correction applied to {moved} vertices")

    tot = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in ms)
    print(f"[final] {tot} tris total")
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
