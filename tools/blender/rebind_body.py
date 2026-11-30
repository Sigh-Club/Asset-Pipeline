#!/usr/bin/env python3
"""rebind_body.py — replace the failed envelope binding with real, verifiable weights.

Measured defect (2026-11-28): the body carries 11,162 vertices, of which **7,144 are on
`neutral_bone`** and `shin_L/R`, `foot_L/R`, `toe_L/R` hold **zero** weight. The legs
therefore never deform, and the earlier envelope bind is the cause.

This script rebuilds weights deterministically from bone segment distance with a smooth
falloff, two influences per vertex, normalised to 1.0 — then reports coverage per bone so
the result can be checked rather than assumed. Deterministic beats elegant here: it works on
a decimated, non-manifold mesh where heat weighting gives up.

  blender -b --python rebind_body.py -- --body body.glb --out body_bound.glb
"""
import bpy, json, math, os, sys
from mathutils import Vector

DEFORM = ["pelvis", "spine_01", "spine_02", "spine_03", "chest", "neck", "head",
          "clavicle_L", "upperarm_L", "lowerarm_L", "hand_L",
          "clavicle_R", "upperarm_R", "lowerarm_R", "hand_R",
          "thigh_L", "shin_L", "foot_L", "toe_L",
          "thigh_R", "shin_R", "foot_R", "toe_R"]
# bones that must not receive body weights even though they exist
EXCLUDE = {"root", "neutral_bone", "jaw"} | {b for b in [
    "socket_head", "socket_backpack", "socket_shoulder_L", "socket_shoulder_R",
    "socket_weapon_L", "socket_weapon_R", "socket_hip_L", "socket_hip_R"]}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/body_bound.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def seg_distance(p, a, b):
    ab = b - a
    denom = ab.dot(ab)
    t = 0.0 if denom < 1e-9 else max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]
    body = max([o for o in bpy.context.scene.objects if o.type == 'MESH'],
               key=lambda o: len(o.data.vertices))
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    segs = {}
    for name in DEFORM:
        b = arm.data.bones.get(name)
        if b is None:
            print(f"[rebind] missing bone {name}")
            continue
        segs[name] = (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
    print(f"[rebind] {len(segs)} deform bones available")

    for vg in list(body.vertex_groups):
        body.vertex_groups.remove(vg)
    groups = {n: body.vertex_groups.new(name=n) for n in segs}

    counts = {n: 0 for n in segs}
    worst = 0.0
    for v in body.data.vertices:
        p = body.matrix_world @ v.co
        d = sorted(((seg_distance(p, *segs[n]), n) for n in segs))[:2]
        # inverse-square falloff between the two nearest bones, then normalise
        w = [(1.0 / max(dd, 1e-4) ** 2, n) for dd, n in d]
        tot = sum(x for x, _ in w)
        for x, n in w:
            wt = x / tot
            if wt > 0.02:
                groups[n].add([v.index], wt, 'REPLACE')
                counts[n] += 1
        worst = max(worst, d[0][0])

    for m in [m for m in body.modifiers if m.type == 'ARMATURE']:
        body.modifiers.remove(m)
    mod = body.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    arm.data.pose_position = 'POSE'

    covered = {n: c for n, c in counts.items() if c}
    empty = [n for n, c in counts.items() if not c]
    print(f"[rebind] bones with weights: {len(covered)}/{len(segs)}")
    if empty:
        print(f"[rebind] EMPTY (no vertices near): {empty}")
    print("[rebind] per-bone vertex counts: " +
          json.dumps({k: v for k, v in sorted(covered.items())}))
    print(f"[rebind] worst nearest-bone distance {worst:.3f} m")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
