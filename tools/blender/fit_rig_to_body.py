#!/usr/bin/env python3
"""fit_rig_to_body.py — make the skeleton match the body it is supposed to drive.

Measured defect (2026-11-28): inside the body file, the armature's bones span **1.07 m** in
Z (-0.40 to 0.67) while the body mesh spans **1.81 m** (-0.89 to 0.92). The skeleton is both
smaller than the body and offset from it, so no vertex is near the leg bones — which is why
`shin_L/R`, `foot_L/R` and `toe_L/R` held zero weight and 64% of the mesh fell to
`neutral_bone`. Envelope binding cannot work on a skeleton that does not reach the feet.

The rig's own pose is already an A-pose matching the body's stance (shoulder 0.18/0.50,
hand 0.29/0.34 against a body hand at 0.49/0.19), so the pose is not the problem — the
scale and offset are.

This fits the armature to the mesh by measured bounding box, applies the transform, and
leaves the 31 clips alone (bone-local animation is unaffected by an object-level scale).

  blender -b --python fit_rig_to_body.py -- --body body.glb --out body_fitted.glb
"""
import bpy, json, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/body_fitted.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def bbox_of(pts):
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    body = cu.body_mesh()
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    mlo, mhi = bbox_of([body.matrix_world @ Vector(c) for c in body.bound_box])
    blo, bhi = bbox_of([arm.matrix_world @ b.head_local for b in arm.data.bones] +
                       [arm.matrix_world @ b.tail_local for b in arm.data.bones])
    print(f"[fit] mesh  z {mlo.z:.2f}..{mhi.z:.2f} ({mhi.z - mlo.z:.2f} m), "
          f"x {mlo.x:.2f}..{mhi.x:.2f}")
    print(f"[fit] bones z {blo.z:.2f}..{bhi.z:.2f} ({bhi.z - blo.z:.2f} m), "
          f"x {blo.x:.2f}..{bhi.x:.2f}")

    # the body is parented to this armature, so scaling the rig would scale the body with
    # it (measured: 1.82 -> 1.88 m). Detach the body for the fit and restore it afterwards.
    parent = body.parent
    parent_inv = body.matrix_parent_inverse.copy()
    world = body.matrix_world.copy()
    if parent:
        body.parent = None
        body.matrix_world = world
        bpy.context.view_layer.update()

    # 1. scale the skeleton to the body's height, about the origin
    sc = (mhi.z - mlo.z) / max(bhi.z - blo.z, 1e-6)
    arm.scale = tuple(v * sc for v in arm.scale)
    bpy.context.view_layer.update()
    print(f"[fit] scaled skeleton {sc:.3f}x to the body's height")

    # 2. put its lowest bone on the body's floor
    blo2, _ = bbox_of([arm.matrix_world @ b.head_local for b in arm.data.bones] +
                      [arm.matrix_world @ b.tail_local for b in arm.data.bones])
    arm.location.z += mlo.z - blo2.z
    bpy.context.view_layer.update()

    # 3. anatomical X/Y fit against the body's own weighted clusters - the step the bbox
    #    approach lacked, and the reason the kit floated in front of the torso.
    # Z is fitted only from anchors where the bone head coincides with the cluster centre
    # (pelvis, chest, thighs). Head and hand bone heads are joints, not mass centres, so
    # including them would bias the fit by ~0.2 m.
    Z_ANCHORS = {"pelvis", "chest", "thigh_L", "thigh_R"}
    ANCHORS = ["head", "chest", "pelvis", "thigh_L", "thigh_R", "hand_L", "hand_R"]
    pairs = []
    for name in ANCHORS:
        cl = cu.cluster(body, name)
        b = arm.data.bones.get(name)
        if cl and b:
            pairs.append((name, cl["centre"], arm.matrix_world @ b.head_local))
    if pairs:
        dx = sum(c.x - h.x for _, c, h in pairs) / len(pairs)
        dy = sum(c.y - h.y for _, c, h in pairs) / len(pairs)
        zp = [(c, h) for n, c, h in pairs if n in Z_ANCHORS]
        dz = sum(c.z - h.z for c, h in zp) / len(zp) if zp else 0.0
        arm.location.x += dx
        arm.location.y += dy
        arm.location.z += dz
        print(f"[fit] Z offset {dz:+.3f} from {len(zp)} joint anchors")
        bpy.context.view_layer.update()
        resid = []
        for n, c, _ in pairs:
            h = arm.matrix_world @ arm.data.bones[n].head_local
            resid.append((Vector((c.x, c.y, 0)) - Vector((h.x, h.y, 0))).length)
        print(f"[fit] anatomical X/Y offset ({dx:+.3f}, {dy:+.3f}) over {len(pairs)} anchors; "
              f"residual max {max(resid):.3f} m mean {sum(resid)/len(resid):.3f} m")
        for n, c, _ in pairs:
            h = arm.matrix_world @ arm.data.bones[n].head_local
            print(f"[fit]   {n:9s} cluster {tuple(round(v,2) for v in c)} "
                  f"bone {tuple(round(v,2) for v in h)}")

    for name in ("head", "chest", "pelvis", "thigh_L", "shin_L", "foot_L", "hand_L"):
        b = arm.data.bones.get(name)
        if b:
            h = arm.matrix_world @ b.head_local
            inside = (mlo.x <= h.x <= mhi.x and mlo.y <= h.y <= mhi.y and mlo.z <= h.z <= mhi.z)
            print(f"[fit] {name:9s} head {tuple(round(v,2) for v in h)} "
                  f"{'inside' if inside else 'OUTSIDE'} body bbox")

    # bake the object transform so downstream scripts see a 1:1 rig
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
