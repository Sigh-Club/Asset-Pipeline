#!/usr/bin/env python3
"""clip_envelope.py — measure the rotation range the shipped clips actually reach.

A stress pose is only a fair gate if the animation set can reach it. This samples every clip
and records the maximum local rotation per bone, so the deformation test can distinguish
"this pose ships" from "this pose is theoretical".

  blender -b --python clip_envelope.py -- --unit unit.glb --out envelope.json
"""
import bpy, json, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    src = argv[argv.index("--unit") + 1] if "--unit" in argv else None
    out = argv[argv.index("--out") + 1] if "--out" in argv else "/tmp/envelope.json"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = cu.armature()
    arm.data.pose_position = 'POSE'
    ad = arm.animation_data
    env = {}
    tracks = [t for t in (ad.nla_tracks if ad else [])]
    for t in tracks:
        for other in tracks:
            other.mute = other is not t
            for st in other.strips:
                st.mute = other is not t
        for st in t.strips:
            f0, f1 = int(st.frame_start), int(st.frame_end)
            for f in range(f0, min(f1, f0 + 120) + 1):
                bpy.context.scene.frame_set(f)
                bpy.context.view_layer.update()
                for pb in arm.pose.bones:
                    # matrix_basis does not include NLA evaluation; measure the delta
                    # between the posed matrix and the bone's rest matrix instead
                    rest = pb.bone.matrix_local.to_quaternion()
                    cur = pb.matrix.to_quaternion()
                    ang = math.degrees((cur @ rest.inverted()).angle)
                    if ang > env.get(pb.name, 0.0):
                        env[pb.name] = ang
    env = {k: round(v, 1) for k, v in sorted(env.items(), key=lambda kv: -kv[1])}
    print(f"[env] clips sampled: {len(tracks)}")
    for k in ("upperarm_L", "upperarm_R", "clavicle_L", "clavicle_R",
              "thigh_L", "thigh_R", "shin_L", "shin_R", "lowerarm_L"):
        print(f"[env] {k:12s} max local rotation {env.get(k, 0.0):5.1f} deg")
    json.dump(env, open(out, "w"), indent=2)
    print(f"[env] written to {out}")


if __name__ == "__main__":
    main()
