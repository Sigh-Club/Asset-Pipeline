#!/usr/bin/env python3
"""assemble_unit.py — build the unit from the part library, bound to real bones.

This version replaces the hand-tuned placement with the shared contract in
`coordinate_utils.py`: every part is placed at a named socket and bound rigidly (weight 1.0)
to the bone that socket resolves to. Hard-surface armour does not deform, so one bone per
part is the correct answer — not a smooth weight across four bones.

`assembly_tests.py` is the acceptance gate for this script. Run it on the output; it checks
height, facing, symmetry, socket proximity, vertical order, binding and bone-follow.

  blender -b --python assemble_unit.py -- --body body_bound.glb --parts out/parts --out unit.glb
"""
import bpy, json, math, os, sys
from mathutils import Vector, Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# part -> (socket, metric size at 1.80 m, (right, forward, up) offset in metres, rot deg,
#          mirror side)
PARTS = {
    "helm":             ("helm",       (0.25, 0.27, 0.25), (0.000, 0.005, -0.125), (0, 0, 0), None),
    "cuirass":          ("cuirass",    (0.40, 0.28, 0.38), (0.000, 0.000, 0.00), (0, 0, 0), None),
    "backpack":         ("backpack",   (0.32, 0.18, 0.36), (0.000, -0.02, 0.02), (0, 0, 0), None),
    "belt":             ("belt",       (0.34, 0.26, 0.11), (0.000, 0.000, 0.03), (0, 0, 0), None),
    "servo_ring":       ("servo_ring", (0.38, 0.28, 0.09), (0.000, 0.000, 0.04), (0, 0, 0), None),
    "pauldron_1":       ("pauldron_L", (0.20, 0.22, 0.15), (0.010, 0.000, -0.085), (0, 0, 0), None),
    "pauldron_-1":      ("pauldron_R", (0.20, 0.22, 0.15), (-0.010, 0.000, -0.085), (0, 0, 0), None),
    "boot":             ("boot_L",     (0.14, 0.30, 0.17), (0.000, 0.000, 0.02), (0, 0, 0), "R"),
    "glove":            ("glove_L",    (0.13, 0.12, 0.22), (0.000, 0.000, 0.00), (0, 0, 0), "R"),
    "knee":             ("knee_L",     (0.15, 0.14, 0.15), (0.000, 0.030, 0.12), (0, 0, 0), "R"),
    "rifle_suppressed": ("weapon_R",   (0.08, 0.27, 0.99), (0.000, 0.10, 0.00), (90, 0, 0), None),
}
# sockets whose mirrored counterpart is the _R bone
MIRROR_TO_R = {"boot_L": "boot_R", "glove_L": "glove_R", "knee_L": "knee_R"}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "parts": None, "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def obj_bbox(ob):
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, (lo + hi) * 0.5, (hi - lo)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    body = cu.body_mesh()
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()
    frame = cu.body_frame(body)
    k = frame["k"]
    print(f"[assemble] body {frame['height']:.2f} m, factor {k:.3f}, facing {cu.facing_sign(body):+.0f}")

    done, problems = [], []
    for part, (socket, size, off, rot, mirror) in PARTS.items():
        path = os.path.join(a["parts"], f"{part}.glb")
        if not os.path.exists(path):
            problems.append(f"{part}: missing file"); continue

        for side in ([None, mirror] if mirror else [None]):
            sock = socket if side is None else MIRROR_TO_R[socket]
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=path)
            new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
            if not new:
                problems.append(f"{part}: imported no mesh"); continue
            bpy.ops.object.select_all(action='DESELECT')
            for o in new:
                o.select_set(True)
            bpy.context.view_layer.objects.active = new[0]
            if len(new) > 1:
                bpy.ops.object.join()
            ob = bpy.context.view_layer.objects.active
            ob.name = part if side is None else f"{part}_R"

            lo, hi, ctr, dim = obj_bbox(ob)
            if any(d < 1e-6 for d in dim):
                problems.append(f"{part}: degenerate"); continue
            ob.scale = (size[0] * k / dim.x, size[1] * k / dim.y, size[2] * k / dim.z)
            ob.rotation_mode = 'QUATERNION'
            ob.rotation_quaternion = Euler(
                tuple(math.radians(v) for v in rot), 'XYZ').to_quaternion()
            bpy.context.view_layer.update()

            cu.place_at_socket(ob, arm, sock, tuple(v * k for v in off))
            bone = cu.bind_rigid(ob, arm, sock)
            _, _, fc, fd = obj_bbox(ob)
            print(f"[part] {ob.name:18s} -> {bone:18s} ctr {tuple(round(v,2) for v in fc)}")
            done.append(ob.name)

    print(f"[assemble] placed {len(done)} parts: {done}")
    if problems:
        print(f"[assemble] PROBLEMS {problems}")
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons)
               for o in bpy.context.scene.objects if o.type == 'MESH')
    print(f"[assemble] {tris} tris total (soft budget 4000)")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
