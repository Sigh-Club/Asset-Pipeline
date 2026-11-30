#!/usr/bin/env python3
"""make_shell_parts.py — armour as an offset shell of the body, and an under-suit.

Why the kit read as floating slabs: every part was a free-standing primitive placed near the
body. A character artist does not do that. They duplicate the body surface, smooth it down,
offset it outward, cut it into panels and thicken it, so the armour *is* the body surface
pushed out. That is why a fused reconstruction reads better than a modular kit of lofts - it
has that continuity by accident.

This builds the main body-wrapping pieces that way:

  body surface -> region mask (by bone) -> smooth -> solidify outward -> bevel -> part

and an under-suit: the body offset 4 mm in a dark low-contrast material, so no skin shows
anywhere except the head and hands. In this era there is essentially no bare skin on a
soldier; gaps were always covered by cloth or mesh.

Lofts stay for genuinely free-standing items - helmet, pauldron caps, backpack, weapon.

  blender -b --python make_shell_parts.py -- --body body.glb --out /opt/ioa/out/shells
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# name -> (bones defining the region, radius around those bones, thickness, bevel, tri budget)
# Regions are masked by DISTANCE to the bone, not by vertex weights: heat weighting left
# shin/upperarm/forearm groups empty on this body, so a weight-based mask found no vertices.
REGIONS = {
    "cuirass_shell": (["spine_01", "spine_02", "spine_03", "chest"], 0.24, 0.018, 0.004, 1400),
    "hip_guard":     (["pelvis"], 0.20, 0.016, 0.004, 700),
    "thigh_plate_L": (["thigh_L"], 0.19, 0.014, 0.003, 800),
    "thigh_plate_R": (["thigh_R"], 0.19, 0.014, 0.003, 800),
    "shin_plate_L":  (["shin_L"], 0.19, 0.014, 0.003, 700),
    "shin_plate_R":  (["shin_R"], 0.19, 0.014, 0.003, 700),
    "upperarm_L":    (["upperarm_L"], 0.17, 0.012, 0.003, 600),
    "upperarm_R":    (["upperarm_R"], 0.17, 0.012, 0.003, 600),
    "forearm_L":     (["lowerarm_L"], 0.17, 0.012, 0.003, 600),
    "forearm_R":     (["lowerarm_R"], 0.17, 0.012, 0.003, 600),
}
DARK = (0.055, 0.060, 0.070)


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/shells"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def mat(name, rgb, rough=0.62):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


def region_patch(body, bones, radius, arm):
    """Duplicate the body and keep only the vertices weighted to the given bones."""
    dup = body.copy()
    dup.data = body.data.copy()
    dup.name = "patch"
    bpy.context.scene.collection.objects.link(dup)
    vg = dup.vertex_groups.new(name="region")
    segs = []
    for b in bones:
        bone = arm.data.bones.get(b)
        if bone:
            segs.append((arm.matrix_world @ bone.head_local, arm.matrix_world @ bone.tail_local))
    idx = []
    for v in dup.data.vertices:
        p = dup.matrix_world @ v.co
        for h0, t0 in segs:
            ab = t0 - h0
            den = ab.dot(ab)
            tt = 0.0 if den < 1e-9 else max(0.0, min(1.0, (p - h0).dot(ab) / den))
            if (p - (h0 + ab * tt)).length <= radius:
                idx.append(v.index)
                break
    if not idx:
        bpy.data.objects.remove(dup, do_unlink=True)
        return None
    vg.add(idx, 1.0, 'REPLACE')
    bpy.ops.object.select_all(action='DESELECT')
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    m = dup.modifiers.new("mask", 'MASK')
    m.vertex_group = "region"
    bpy.ops.object.modifier_apply(modifier=m.name)
    # drop the selection helper so it does not ship
    for g in list(dup.vertex_groups):
        if g.name == "region":
            dup.vertex_groups.remove(g)
    return dup


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    body = cu.body_mesh()
    os.makedirs(a["out"], exist_ok=True)
    made = []

    arm = cu.armature()
    for name, (bones, radius, thick, bev, budget) in REGIONS.items():
        dup = region_patch(body, bones, radius, arm)
        if dup is None:
            print(f"[shell] {name}: no vertices for {bones}"); continue
        bpy.context.view_layer.objects.active = dup
        # armour is lower-frequency than skin: smooth the muscle detail away first
        sm = dup.modifiers.new("smooth", 'SMOOTH')
        sm.factor = 0.6
        sm.iterations = 8
        bpy.ops.object.modifier_apply(modifier=sm.name)
        # the imported body's normals are not reliably outward, and Solidify with offset=+1
        # pushed the shell INSIDE the body - which rendered as z-fighting speckle
        bm = bmesh.new(); bm.from_mesh(dup.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(dup.data); bm.free()
        # a shell needs its own material or it inherits the body's skin colour
        dup.data.materials.clear()
        dup.data.materials.append(mat("forge_blue", (0.188, 0.282, 0.376)))
        # offset outward with a real rim, which is what makes it read as plate
        so = dup.modifiers.new("solid", 'SOLIDIFY')
        so.thickness = thick
        so.offset = 1.0
        so.use_even_offset = True
        so.use_rim = True
        so.use_flip_normals = False
        bpy.ops.object.modifier_apply(modifier=so.name)
        bv = dup.modifiers.new("bevel", 'BEVEL')
        bv.width = bev
        bv.segments = 1
        bv.limit_method = 'ANGLE'
        bv.angle_limit = math.radians(40)
        bpy.ops.object.modifier_apply(modifier=bv.name)
        tris_now = sum(len(p.vertices) - 2 for p in dup.data.polygons)
        if tris_now > budget:
            dc = dup.modifiers.new("dec", 'DECIMATE')
            dc.ratio = budget / max(tris_now, 1)
            bpy.ops.object.modifier_apply(modifier=dc.name)
        dup.name = name
        tris = sum(len(p.vertices) - 2 for p in dup.data.polygons)
        dim = dup.dimensions
        path = os.path.join(a["out"], f"{name}.glb")
        bpy.ops.object.select_all(action='DESELECT')
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
        made.append(name)
        print(f"[shell] {name:16s} {tris:5d} tris  "
              f"{dim.x*1000:.0f}x{dim.y*1000:.0f}x{dim.z*1000:.0f} mm")
        bpy.data.objects.remove(dup, do_unlink=True)

    # ---- under-suit: the body offset 4 mm, dark, so no skin shows ----
    suit = body.copy()
    suit.data = body.data.copy()
    suit.name = "undersuit"
    bpy.context.scene.collection.objects.link(suit)
    bpy.ops.object.select_all(action='DESELECT')
    suit.select_set(True)
    bpy.context.view_layer.objects.active = suit
    so = suit.modifiers.new("solid", 'SOLIDIFY')
    so.thickness = 0.008
    so.offset = 1.0
    bpy.ops.object.modifier_apply(modifier=so.name)
    tris_now = sum(len(p.vertices) - 2 for p in suit.data.polygons)
    if tris_now > 4000:
        dc = suit.modifiers.new("dec", 'DECIMATE')
        dc.ratio = 4000 / tris_now
        bpy.ops.object.modifier_apply(modifier=dc.name)
    suit.data.materials.clear()
    suit.data.materials.append(mat("undersuit", DARK, 0.75))
    tris = sum(len(p.vertices) - 2 for p in suit.data.polygons)
    path = os.path.join(a["out"], "undersuit.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
    made.append("undersuit")
    print(f"[shell] {'undersuit':16s} {tris:5d} tris  (dark, full coverage)")

    print(f"[shell] {len(made)} pieces -> {a['out']}")


if __name__ == "__main__":
    main()
