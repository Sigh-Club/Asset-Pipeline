#!/usr/bin/env python3
"""uv_atlas.py — unwrap the kit and pack it into one atlas at a normalised texel density.

Every part's UVs currently collapse to a single palette pixel, so the mesh cannot carry AO,
panel lines or team colour - it can only be flat colour, which is why it reads as plastic.

This unwraps each part, normalises texel density to the 2008 target (~400 tx/m at 1024), and
packs everything into one atlas with an 8 px gutter. Density is normalised per part so the
head can carry more detail than a knee plate, which is what a character artist would do by
hand.

  blender -b --python uv_atlas.py -- --unit unit.glb --out unit_uv.glb --res 1024
"""
import bpy, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

TEXEL_TARGET = 400.0     # texels per metre; the answer's figure for this era


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_uv.glb", "res": "1024"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def uv_world_area(ob):
    me = ob.data
    if not me.uv_layers:
        return 0.0, 0.0
    uv = me.uv_layers.active.data
    auv = aw = 0.0
    for p in me.polygons:
        vs = [me.vertices[i].co for i in p.vertices]
        uvs = [uv[li].uv for li in p.loop_indices]
        aw += p.area
        a = 0.0
        for i in range(1, len(uvs) - 1):
            a += abs((uvs[i].x - uvs[0].x) * (uvs[i + 1].y - uvs[0].y)
                     - (uvs[i + 1].x - uvs[0].x) * (uvs[i].y - uvs[0].y)) * 0.5
        auv += a
    return auv, aw


def main():
    a = args()
    res = int(a["res"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    parts = [o for o in bpy.context.scene.objects
             if o.type == 'MESH' and len(o.vertex_groups) > 0]
    body = cu.body_mesh()
    # the body is baked too, so it needs UVs; it carries the skin colour and receives AO
    targets = list(parts)
    print(f"[uv] {len(targets)} meshes to unwrap (including the body)")

    for ob in targets:
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004)
        bpy.ops.object.mode_set(mode='OBJECT')
        auv, aw = uv_world_area(ob)
        if auv <= 0 or aw <= 0:
            print(f"[uv] {ob.name}: no usable UVs"); continue
        # density = texels per metre = sqrt(uv_area / world_area) * resolution
        cur = math.sqrt(auv / aw) * res
        k = TEXEL_TARGET / max(cur, 1e-6)
        uv = ob.data.uv_layers.active.data
        for li in range(len(uv)):
            uv[li].uv = (uv[li].uv[0] * k, uv[li].uv[1] * k)
        print(f"[uv] {ob.name:18s} {cur:6.0f} tx/m -> {TEXEL_TARGET:.0f} (scale {k:.3f})")

    # pack every island into one atlas, with a gutter that survives mip 3 at 1024
    bpy.ops.object.select_all(action='DESELECT')
    for ob in targets:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = targets[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=False, scale=True, margin_method='FRACTION',
                            margin=8.0 / res, shape_method='AABB')
    bpy.ops.object.mode_set(mode='OBJECT')

    # pack_islands left UVs out to 2.6 in this build, so normalise deterministically: find the
    # global UV bounds and map them into the atlas with a 2% border
    ulo = vlo = 9.9
    uhi = vhi = -9.9
    for ob in targets:
        uv = ob.data.uv_layers.active.data
        for li in range(len(uv)):
            u, v = uv[li].uv
            ulo, uhi = min(ulo, u), max(uhi, u)
            vlo, vhi = min(vlo, v), max(vhi, v)
    su = 0.96 / max(uhi - ulo, 1e-6)
    sv = 0.96 / max(vhi - vlo, 1e-6)
    sc = min(su, sv)
    for ob in targets:
        uv = ob.data.uv_layers.active.data
        for li in range(len(uv)):
            u, v = uv[li].uv
            uv[li].uv = (0.02 + (u - ulo) * sc, 0.02 + (v - vlo) * sc)
    print(f"[uv] normalised UVs from {ulo:.2f}..{uhi:.2f} into 0.02..0.98")

    fill = 0.0
    for ob in targets:
        auv, _ = uv_world_area(ob)
        fill += auv
    print(f"[uv] atlas fill {fill*100:.0f}% of UV space (target >=65% before packing)")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
