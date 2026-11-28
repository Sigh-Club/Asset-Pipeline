#!/usr/bin/env python3
"""split_into_parts.py — turn a fused generated mesh into a DoW2-style part kit.

The reference games ship units as assemblies of separate parts ("a unit is a kit, not a
mesh", docs/UNIT_KIT_METHODOLOGY.md §2), with gear attached at markers and one material
per draw call. Image-to-3D always returns ONE fused shell, so the arms sit inside the
torso. This script cuts that shell along body-region seams, closes each part into its own
solid, and names them, so the unit can be rigged per part instead of as one blob.

No new concept art is required: the seams come from the geometry itself.

Usage:
  blender -b --python split_into_parts.py -- --blend unit.blend --out out/parts.blend
"""
import bpy, bmesh, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"blend": None, "out": "/tmp/parts.blend", "thickness": 0.012}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["thickness"] = float(a["thickness"])
    return a


PARTS = [
    # name, z_min, z_max, x_min, x_max  (normalised 0..1 body space, x -0.5..0.5)
    ("head",    0.90, 1.01, -0.5, 0.5),
    ("arm_l",   0.42, 0.92, -0.5, -0.18),
    ("arm_r",   0.42, 0.92,  0.18, 0.5),
    ("torso",   0.55, 0.90, -0.5, 0.5),
    ("pelvis",  0.42, 0.55, -0.5, 0.5),
    ("thigh_l", 0.22, 0.42, -0.5, -0.02),
    ("thigh_r", 0.22, 0.42,  0.02, 0.5),
    ("shin_l",  0.05, 0.22, -0.5, -0.02),
    ("shin_r",  0.05, 0.22,  0.02, 0.5),
    ("foot_l", -0.01, 0.05, -0.5, -0.02),
    ("foot_r", -0.01, 0.05,  0.02, 0.5),
]


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["blend"])
    src = [o for o in bpy.context.scene.objects
           if o.type == 'MESH' and not o.name.lower().startswith(("high", "source"))][0]
    me = src.data

    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in me.vertices:
        w = src.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    sx = max(mx.x - mn.x, 1e-6); sz = max(mx.z - mn.z, 1e-6)

    def part_of(c):
        x = (c[0] - mn.x) / sx - 0.5
        z = (c[2] - mn.z) / sz
        for name, z0, z1, x0, x1 in PARTS:
            if z0 <= z < z1 and x0 <= x < x1:
                return name
        return "misc"

    # assign one material slot per part, then split by material in a single operation
    # (separating part-by-part invalidates face indices after each cut)
    for poly in me.polygons:
        poly.material_index = 0
    me.materials.clear()
    slot_of = {}
    for name, *_ in PARTS + [("misc", 0, 0, 0, 0)]:
        m = bpy.data.materials.new(name)
        me.materials.append(m)
        slot_of[name] = len(me.materials) - 1

    counts = {}
    for poly in me.polygons:
        c = src.matrix_world @ poly.center
        name = part_of((c.x, c.y, c.z))
        poly.material_index = slot_of[name]
        counts[name] = counts.get(name, 0) + 1
    print("[split] " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))

    bpy.ops.object.select_all(action='DESELECT')
    src.select_set(True)
    bpy.context.view_layer.objects.active = src
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.separate(type='MATERIAL')
    bpy.ops.object.mode_set(mode='OBJECT')

    made = []
    for o in [x for x in bpy.context.scene.objects if x.type == 'MESH']:
        if not o.data.materials:
            continue
        name = o.data.materials[0].name
        o.name = name
        sol = o.modifiers.new("solid", 'SOLIDIFY')
        sol.thickness = a["thickness"]
        sol.offset = 0.0
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=sol.name)
        made.append(name)
        print(f"[split] {name}: {len(o.data.polygons)} faces, solidified")

    print(f"[split] {len(made)} part(s): {sorted(made)}")
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a["out"])
    print("[ok] saved", a["out"])


if __name__ == "__main__":
    main()
