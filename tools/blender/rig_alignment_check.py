#!/usr/bin/env python3
"""rig_alignment_check.py — measure the pivot and orientation error between our rig and MPFB's.

The MPFB-authored skin scored worse than a heat solve once bound to our rig. The hypothesis
was bone roll, but the error that actually matters when weights move between skeletons is
the pivot: a weight authored around one joint position deforms wrongly when the joint is
somewhere else. This measures, per mapped bone pair, the head distance and the orientation
delta, so the fix is aimed at the real error rather than a guess.

  blender -b --python rig_alignment_check.py -- --rig our_rig.glb [--json out.json]
"""
import bpy, json, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# our bone -> MPFB game_engine bone
PAIRS = {
    "pelvis": "pelvis", "spine_01": "spine_01", "spine_02": "spine_02",
    "chest": "spine_03", "neck": "neck_01", "head": "head",
    "clavicle_L": "clavicle_l", "upperarm_L": "upperarm_l", "lowerarm_L": "lowerarm_l",
    "hand_L": "hand_l", "thigh_L": "thigh_l", "shin_L": "calf_l", "foot_L": "foot_l",
    "toe_L": "ball_l",
    "clavicle_R": "clavicle_r", "upperarm_R": "upperarm_r", "lowerarm_R": "lowerarm_r",
    "hand_R": "hand_r", "thigh_R": "thigh_r", "shin_R": "calf_r", "foot_R": "foot_r",
    "toe_R": "ball_r",
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"rig": None, "json": None}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mpfb')
    from bl_ext.user_default.mpfb.services.humanservice import HumanService

    human = HumanService.create_human()
    HumanService.add_builtin_rig(human, 'game_engine')
    mpfb = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]
    if human.data.shape_keys:
        human.shape_key_clear()
    # normalise the MPFB body to 1.80 m so the comparison is in the same space as our unit
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    h = max(p.z for p in pts) - min(p.z for p in pts)
    k = 1.80 / h
    human.scale = (k, k, k)
    bpy.context.view_layer.update()
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    human.location.z += -min(p.z for p in pts)
    bpy.ops.object.select_all(action='DESELECT')
    human.select_set(True)
    mpfb.select_set(True)
    bpy.context.view_layer.objects.active = mpfb
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    before = {o.name for o in bpy.context.scene.objects if o.type == 'ARMATURE'}
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    # pick the armature the import added, not MPFB's (both are called Human.rig)
    ours = [o for o in bpy.context.scene.objects
            if o.type == 'ARMATURE' and o.name not in before][0]
    print(f"[align] ours={ours.name} ({len(ours.data.bones)} bones), "
          f"mpfb={mpfb.name} ({len(mpfb.data.bones)} bones)")

    rows = []
    for ob, obn in ((ours, "ours"), (mpfb, "mpfb")):
        ob.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    for ob_name, mp_name in PAIRS.items():
        ob = ours.data.bones.get(ob_name)
        mb = mpfb.data.bones.get(mp_name)
        if ob is None or mb is None:
            continue
        oh = ours.matrix_world @ ob.head_local
        mh = mpfb.matrix_world @ mb.head_local
        dist = (oh - mh).length
        # orientation delta: swing (between bone Y axes) and the residual twist
        oy = (ours.matrix_world.to_3x3() @ ob.matrix_local.to_3x3()).col[1].normalized()
        my = (mpfb.matrix_world.to_3x3() @ mb.matrix_local.to_3x3()).col[1].normalized()
        swing = math.degrees(oy.angle(my)) if oy.length and my.length else 0.0
        rows.append({"bone": ob_name, "mpfb": mp_name,
                     "head_delta_m": round(dist, 4), "swing_deg": round(swing, 1)})

    rows.sort(key=lambda r: -r["head_delta_m"])
    for r in rows:
        print(f"[align] {r['bone']:12s} vs {r['mpfb']:12s} pivot {r['head_delta_m']*100:6.2f} cm  "
              f"swing {r['swing_deg']:5.1f} deg")

    worst = rows[0] if rows else None
    over = [r for r in rows if r["head_delta_m"] > 0.02]
    print(f"[align] worst pivot error {worst['head_delta_m']*100:.2f} cm on {worst['bone']}"
          if worst else "[align] no pairs")
    print(f"[align] {len(over)}/{len(rows)} bones are more than 2 cm from their MPFB joint")
    if a["json"]:
        json.dump(rows, open(a["json"], "w"), indent=2)


if __name__ == "__main__":
    main()
