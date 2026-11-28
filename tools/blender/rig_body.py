#!/usr/bin/env python3
"""rig_body.py — skin a weaponless body to the 35-bone reference rig.

The base body is built weaponless in an A-pose precisely so it can be rigged and then
have parts attached. This script fits the reference skeleton, auto-weights the body, and
exports with the clips, ready for equip_weapon.py.

Usage:
  blender -b --python rig_body.py -- --body soldier.glb --rig ref.glb --out out/rigged.glb
"""
import bpy, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "rig": None, "out": "/tmp/rigged.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    body = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    body.name = "body"

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    imported = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in imported if o.type == 'ARMATURE'][0]
    ref_meshes = [o for o in imported if o.type == 'MESH']

    bpy.context.view_layer.update()
    bmn = Vector((1e9,)*3); bmx = Vector((-1e9,)*3)
    for v in body.data.vertices:
        w = body.matrix_world @ v.co
        for i in range(3):
            bmn[i] = min(bmn[i], w[i]); bmx[i] = max(bmx[i], w[i])
    rmn = Vector((1e9,)*3); rmx = Vector((-1e9,)*3)
    for o in (ref_meshes or [arm]):
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                rmn[i] = min(rmn[i], w[i]); rmx[i] = max(rmx[i], w[i])
    sc = (bmx.z - bmn.z) / max(rmx.z - rmn.z, 1e-6)
    # the reference rig's stance is narrower than ours: match X to the body's leg spacing
    # or the weights pull both legs onto the same bones and they collapse together
    arm.scale = (sc, sc, sc)
    arm.location = (0, 0, bmn.z - rmn.z * sc)
    bpy.context.view_layer.update()
    leg_bone = "thigh_L" if "thigh_L" in arm.data.bones else None
    if leg_bone:
        rig_leg_x = abs((arm.matrix_world @ arm.data.bones[leg_bone].head_local).x)
        # our body's left leg centre, from the generated parts
        body_leg_x = 0.105 * (bmx.z - bmn.z)
        if rig_leg_x > 1e-4:
            xs = body_leg_x / rig_leg_x
            arm.scale = (sc * xs, sc, sc)
            bpy.context.view_layer.update()
            print(f"[rig] stance matched: rig leg x {rig_leg_x:.3f} -> {body_leg_x:.3f} (x{xs:.2f})")

    ref_actions = list(bpy.data.actions)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity(); pb.custom_shape = None
    for o in ref_meshes:
        bpy.data.objects.remove(o, do_unlink=True)

    # Automatic (bone-heat) weights FAIL on disconnected geometry: our kit body is 38
    # separate boxes joined into one mesh, so heat weighting assigns nothing and the
    # export carries no skin. Assign each vertex to its nearest bone instead - rigid, but
    # deterministic, and the reference does the same for armour plates.
    from mathutils import Vector as V
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()
    segs = []
    for b in arm.data.bones:
        h = arm.matrix_world @ b.head_local
        t = arm.matrix_world @ b.tail_local
        segs.append((b.name, h, t))

    def nearest_bone(p):
        best, bestd = None, 1e18
        for name, h, t in segs:
            ab = t - h
            L2 = ab.length_squared
            u = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, (p - h).dot(ab) / L2))
            d = (p - (h + ab * u)).length
            if d < bestd:
                best, bestd = name, d
        return best

    for vg in list(body.vertex_groups):
        body.vertex_groups.remove(vg)
    groups = {b.name: body.vertex_groups.new(name=b.name) for b in arm.data.bones}
    # widen the envelopes so a limb's verts bind to its own bone with falloff
    for b in arm.data.bones:
        b.envelope_distance = 0.35
        b.head_radius = 0.10
        b.tail_radius = 0.10
    assigned = {}
    for v in body.data.vertices:
        w = body.matrix_world @ v.co
        scores = []
        for name, h, t in segs:
            ab = t - h
            L2 = ab.length_squared
            u = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, (w - h).dot(ab) / L2))
            d = (w - (h + ab * u)).length
            scores.append((1.0 / (d + 0.02) ** 2, name))
        scores.sort(reverse=True)
        total = sum(s for s, _ in scores[:3])
        for s_, name in scores[:3]:
            groups[name].add([v.index], s_ / total, 'REPLACE')
        assigned[scores[0][1]] = assigned.get(scores[0][1], 0) + 1
    arm.data.pose_position = 'POSE'
    print(f"[rig] rigid nearest-bone skin: {len(assigned)} bones used, "
          f"{sum(assigned.values())} verts")
    mod = body.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    body.parent = arm
    body.matrix_parent_inverse = arm.matrix_world.inverted()
    print(f"[rig] groups={len(body.vertex_groups)}")

    if ref_actions:
        arm.animation_data_create()
        for act in ref_actions:
            try:
                tr = arm.animation_data.nla_tracks.new()
                tr.name = act.name
                tr.strips.new(act.name, int(act.frame_range[0]), act)
            except Exception:
                pass
        print(f"[clips] {len(ref_actions)} attached")

    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o is not body:
            bpy.data.objects.remove(o, do_unlink=True)
    # diagnostics: the skin only exports if the modifier and parent survive the purge
    print("[check] body modifiers:", [(m.type, getattr(m, 'object', None) and m.object.name) for m in body.modifiers])
    print("[check] scene objects:", [(o.name, o.type) for o in bpy.context.scene.objects])
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    print("[check] after purge:", [(o.name, o.type) for o in bpy.context.scene.objects])
    print("[check] body modifiers:", [(m.type, getattr(m, 'object', None) and m.object.name) for m in body.modifiers])

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
