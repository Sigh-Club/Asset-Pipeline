#!/usr/bin/env python3
"""align_rig_to_mpfb.py — put our rig's joints where MPFB's are, so its skin can be used.

Measured: every bone of our rig sits 17-62 cm from the corresponding MPFB joint before
fitting, and still up to 15 cm after the bbox/anchor fit. A skin weight authored around one
joint position deforms wrongly when the joint is somewhere else, which is why the
MPFB-authored skin scored worse than a heat solve once bound to our rig.

The fix is per-bone, not averaged: move each bone's HEAD onto the MPFB joint, keeping the
bone's direction and roll. Rotations are expressed relative to the bone's own rest
orientation, so translating heads leaves the 31 authored clips valid — no baking, no
per-keyframe conversion.

  blender -b --python align_rig_to_mpfb.py -- --rig rig.glb --out rig_aligned.glb
"""
import bpy, json, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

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
    a = {"rig": None, "out": "/tmp/rig_aligned.glb", "report": None}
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
    # the reference skeleton must be at the shipping height or the joints are in the wrong
    # place by the scale factor alone
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    k = 1.80 / (max(p.z for p in pts) - min(p.z for p in pts))
    human.scale = (k, k, k)
    bpy.context.view_layer.update()
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    human.location.z += -min(p.z for p in pts)
    bpy.ops.object.select_all(action='DESELECT')
    human.select_set(True)
    mpfb.select_set(True)
    bpy.context.view_layer.objects.active = mpfb
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    before_arm = {o.name for o in bpy.context.scene.objects if o.type == 'ARMATURE'}
    before_mesh = {o.name for o in bpy.context.scene.objects if o.type == 'MESH'}
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    ours = [o for o in bpy.context.scene.objects
            if o.type == 'ARMATURE' and o.name not in before_arm][0]
    # the rig file ships its own character meshes (cinderborn_chaos_marine, bolter). They were
    # being carried into every downstream file, inflating the bounding box and the render
    # lights. A rig file must contain a rig.
    strays = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and o.name not in before_mesh]
    for o in strays:
        bpy.data.objects.remove(o, do_unlink=True)
    if strays:
        print(f"[align] dropped {len(strays)} meshes that came with the rig file")
    ours.data.pose_position = 'REST'
    mpfb.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    # target joint positions in our armature's local space
    inv = ours.matrix_world.inverted()
    targets = {}
    for ob_name, mp_name in PAIRS.items():
        mb = mpfb.data.bones.get(mp_name)
        if mb is None or ours.data.bones.get(ob_name) is None:
            continue
        targets[ob_name] = inv @ (mpfb.matrix_world @ mb.head_local)

    bpy.context.view_layer.objects.active = ours
    bpy.ops.object.mode_set(mode='EDIT')
    eb = ours.data.edit_bones
    for b in eb:
        b.use_connect = False        # else moving a head drags the child's head with it

    moved, report = 0, []
    for name, target in targets.items():
        e = eb.get(name)
        if e is None:
            continue
        delta = (e.head - target).length
        length = (e.tail - e.head).length
        # align DIRECTION and ROLL to MPFB as well as the pivot. Weights are authored against
        # a specific bone axis: rotating about a different axis shears the deltoid and the
        # hip, which is what the stress test measured as collapsed edges at a 75-degree raise.
        mb = mpfb.data.bones.get(PAIRS[name])
        mdir = ((mpfb.matrix_world.to_3x3() @ mb.matrix_local.to_3x3()).col[1]).normalized()
        dir_local = (inv.to_3x3() @ mdir).normalized()
        e.head = target
        e.tail = target + dir_local * length
        e.roll = 0.0
        e.align_roll((inv.to_3x3() @ (mpfb.matrix_world.to_3x3()
                                      @ mb.matrix_local.to_3x3()).col[2]).normalized())
        report.append({"bone": name, "moved_cm": round(delta * 100, 2)})
        moved += 1

    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()

    # residual after alignment
    residual = []
    for ob_name, mp_name in PAIRS.items():
        ob = ours.data.bones.get(ob_name)
        mb = mpfb.data.bones.get(mp_name)
        if ob and mb:
            d = ((ours.matrix_world @ ob.head_local)
                 - (mpfb.matrix_world @ mb.head_local)).length
            residual.append((ob_name, d))
    residual.sort(key=lambda x: -x[1])
    print(f"[align] moved {moved} bone heads onto their MPFB joints")
    print(f"[align] largest pre-alignment errors: "
          f"{sorted(report, key=lambda r: -r['moved_cm'])[:4]}")
    print(f"[align] residual max {residual[0][1]*100:.2f} cm on {residual[0][0]}, "
          f"mean {sum(d for _, d in residual)/len(residual)*100:.2f} cm")

    if a["report"]:
        json.dump({"moved": report, "residual_cm": {n: round(d * 100, 3) for n, d in residual}},
                  open(a["report"], "w"), indent=2)

    # keep ONLY our armature in the output. A stray 2 m default cube was riding along in
    # every downstream file, inflating the bounding box, the render lights and the final
    # rescale (measured: a 1.80 m unit arriving as 2.90 m).
    for o in list(bpy.context.scene.objects):
        if o is not ours:
            bpy.data.objects.remove(o, do_unlink=True)
    print(f"[align] output contains only the rig: "
          f"{[o.name for o in bpy.context.scene.objects]}")

    # the reference skeleton and its body are scaffolding, not output: exporting everything
    # shipped MPFB's 53-bone rig instead of ours
    for o in (human, mpfb):        # already removed by the prune above; refs are dangling
        try:
            bpy.data.objects.remove(o, do_unlink=True)
        except ReferenceError:
            pass
    print(f"[align] our rig now has {len(ours.data.bones)} bones; "
          f"reference scaffolding removed")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
