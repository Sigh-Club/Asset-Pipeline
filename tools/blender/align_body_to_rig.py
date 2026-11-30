#!/usr/bin/env python3
"""align_body_to_rig.py — put the body into the rig's bind pose before weighting.

Measured mismatch (2026-11-28): MPFB's default human is an A-pose (hands at 0.577 of body
height, i.e. hip level), while the bip01 rig is a T-pose (arms horizontal, bone extent
±0.59 m). Binding an A-pose mesh to a T-pose skeleton is what left 64% of the body on
`neutral_bone` and gave shin/foot zero weight: the limbs were nowhere near the bones they
were supposed to follow.

A bind pose must equal the rig's rest pose. So the mesh arms are rotated up to horizontal
about the shoulder joint, with a smooth falloff across the shoulder band so the armpit does
not crease. The rig and its 31 clips are left untouched — that is the whole point.

  blender -b --python align_body_to_rig.py -- --body body.glb --rig rig.glb --out body_tpose.glb
"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

BAND = 0.10        # metres over which the shoulder rotation ramps in


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "rig": None, "out": "/tmp/body_tpose.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    if a["rig"]:
        bpy.ops.import_scene.gltf(filepath=a["rig"])
    arm = cu.armature()
    body = cu.body_mesh()
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    for side, bone in (("L", "upperarm_L"), ("R", "upperarm_R")):
        b = arm.data.bones.get(bone)
        if b is None:
            print(f"[align] no bone {bone}"); continue
        pivot = arm.matrix_world @ b.head_local
        hand = cu.cluster(body, f"hand_{side}")
        if hand is None:
            print(f"[align] no hand cluster for {side}"); continue
        cur = (hand["centre"] - pivot)
        cur.z = cur.z if abs(cur.z) > 1e-6 else 0.0
        cur = cur.normalized()
        target = Vector((1.0 if side == "L" else -1.0, 0.0, 0.0))
        axis = cur.cross(target)
        if axis.length < 1e-6:
            print(f"[align] {side} already horizontal"); continue
        axis.normalize()
        angle = math.acos(max(-1.0, min(1.0, cur.dot(target))))
        R = Matrix.Rotation(angle, 4, axis)
        print(f"[align] {side}: rotating arm {math.degrees(angle):.1f} deg about {tuple(round(v,2) for v in axis)}")

        # apply to the arm vertices only, ramping in across the shoulder band
        moved = 0
        for v in body.data.vertices:
            p = body.matrix_world @ v.co
            if (p.x > 0) != (side == "L"):
                continue
            d = (p - pivot).length
            w = smoothstep((d - BAND * 0.5) / BAND)
            if w <= 0.0:
                continue
            q = pivot + (R.to_3x3() @ (p - pivot)) * w + (p - pivot) * (1 - w)
            v.co = body.matrix_world.inverted() @ q
            moved += 1
        print(f"[align] {side}: {moved} vertices moved")

    bpy.context.view_layer.update()
    lo, hi, ctr, dim = (lambda pts: (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
        (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))) +
         Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))) * 0.5,
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))) -
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    ))([body.matrix_world @ Vector(c) for c in body.bound_box])
    print(f"[align] body now {dim.z:.2f} m tall, x extent {dim.x:.2f} m "
          f"(rig arms are at ±0.59)")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
