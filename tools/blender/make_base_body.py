#!/usr/bin/env python3
"""make_base_body.py — A-pose weaponless base body from MPFB2, skinned to our rig.

Why this is the correct base (research, 2026-11-28): the AI-3D vendors state the input
must be A/T-pose with limbs separated, because "touching or intersecting geometry can make
automatic rigging and weight painting fail" (Meshy help centre). A reconstruction from a
concept sheet is posed holding a weapon, so it can never be a riggable base.

MPFB2 (MakeHuman, CC0) produces an anatomically real human in A-pose. We decimate it to
the reference budget and skin it to the corpus bip01 rig, so the 31 clips still apply.

Usage:
  blender -b --python make_base_body.py -- --rig ref.glb --out out/base_body.glb \
      [--height 1.85] [--tris 4000]
"""
import bpy, os, sys, math
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"rig": None, "out": "/tmp/base_body.glb", "height": 1.85, "tris": 4000}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["height"] = float(a["height"]); a["tris"] = int(a["tris"])
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    human = HumanService.create_human()
    print(f"[body] MPFB human: {len(human.data.vertices)} verts, A-pose, weaponless")

    for o in list(bpy.context.scene.objects):
        if o is not human:
            bpy.data.objects.remove(o, do_unlink=True)

    # scale to our height, feet on the floor, origin centred
    bpy.context.view_layer.update()
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in human.data.vertices:
        w = human.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    k = a["height"] / max(mx.z - mn.z, 1e-6)
    human.scale = (k, k, k)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    human.select_set(True)
    bpy.context.view_layer.objects.active = human
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in human.data.vertices:
        w = human.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    for v in human.data.vertices:
        v.co.x -= (mn.x + mx.x) / 2
        v.co.z -= (mn.z + mx.z) / 2
        v.co.y -= mn.y
    bpy.context.view_layer.update()

    # MPFB's human carries shape keys (morph targets); a modifier cannot be applied over
    # them, so bake the current shape and clear them first
    if human.data.shape_keys:
        print(f"[body] clearing {len(human.data.shape_keys.key_blocks)} shape keys")
        human.shape_key_clear()

    # MPFB masks its helper geometry with a MASK modifier ("Hide helpers"). glTF ignores
    # MASK modifiers, so without applying it the helpers export as visible geometry - that
    # is the "dress" shape. Apply it first.
    for m in [m for m in human.modifiers if m.type == 'MASK']:
        bpy.ops.object.select_all(action='DESELECT')
        human.select_set(True)
        bpy.context.view_layer.objects.active = human
        bpy.ops.object.modifier_apply(modifier=m.name)
        print(f"[body] applied mask modifier {m.name}")
    for g in [g for g in human.vertex_groups if g.name.lower().startswith('helper')]:
        human.vertex_groups.remove(g)

    # decimate to the reference budget (armour <= 2,500, unit median 3,687)
    before = sum(len(p.vertices) - 2 for p in human.data.polygons)
    m = human.modifiers.new("dec", 'DECIMATE')
    m.decimate_type = 'COLLAPSE'
    m.ratio = a["tris"] / max(before, 1)
    bpy.ops.object.modifier_apply(modifier=m.name)
    for p in human.data.polygons:
        p.use_smooth = False
    print(f"[body] decimated {before} -> {sum(len(p.vertices)-2 for p in human.data.polygons)} tris")

    # a plain material: the concept colours are applied later by the respec stage
    mat = bpy.data.materials.new("body_base"); mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.42, 0.44, 0.48, 1)
    b.inputs["Roughness"].default_value = 0.7
    human.data.materials.clear()
    human.data.materials.append(mat)

    # skin to our bip01 rig: stance-matched, smooth falloff over the nearest bones
    before_set = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    imported = [o for o in bpy.data.objects if o not in before_set]
    arm = [o for o in imported if o.type == 'ARMATURE'][0]
    ref_meshes = [o for o in imported if o.type == 'MESH']

    rmn = Vector((1e9,)*3); rmx = Vector((-1e9,)*3)
    for o in (ref_meshes or [arm]):
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                rmn[i] = min(rmn[i], w[i]); rmx[i] = max(rmx[i], w[i])
    bmn = Vector((1e9,)*3); bmx = Vector((-1e9,)*3)
    for v in human.data.vertices:
        w = human.matrix_world @ v.co
        for i in range(3):
            bmn[i] = min(bmn[i], w[i]); bmx[i] = max(bmx[i], w[i])
    sc = (bmx.z - bmn.z) / max(rmx.z - rmn.z, 1e-6)
    arm.scale = (sc, sc, sc)
    arm.location = (0, 0, bmn.z - rmn.z * sc)
    bpy.context.view_layer.update()
    if "thigh_L" in arm.data.bones:
        rig_x = abs((arm.matrix_world @ arm.data.bones["thigh_L"].head_local).x)
        body_x = 0.105 * (bmx.z - bmn.z)
        if rig_x > 1e-4:
            arm.scale = (sc * body_x / rig_x, sc, sc)
            bpy.context.view_layer.update()
            print(f"[rig] stance matched x{body_x / rig_x:.2f}")

    ref_actions = list(bpy.data.actions)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity(); pb.custom_shape = None
    for o in ref_meshes:
        bpy.data.objects.remove(o, do_unlink=True)

    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()
    segs = [(b.name, arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
            for b in arm.data.bones]
    groups = {b.name: human.vertex_groups.new(name=b.name) for b in arm.data.bones}
    for v in human.data.vertices:
        w = human.matrix_world @ v.co
        scores = []
        for name, h, t in segs:
            ab = t - h
            L2 = ab.length_squared
            u = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, (w - h).dot(ab) / L2))
            d = (w - (h + ab * u)).length
            scores.append((1.0 / (d + 0.02) ** 2, name))
        scores.sort(reverse=True)
        tot = sum(s_ for s_, _ in scores[:3])
        for s_, name in scores[:3]:
            groups[name].add([v.index], s_ / tot, 'REPLACE')
    arm.data.pose_position = 'POSE'
    mod = human.modifiers.new("Armature", 'ARMATURE'); mod.object = arm
    human.parent = arm
    human.matrix_parent_inverse = arm.matrix_world.inverted()
    print(f"[rig] skinned to bip01: {len(human.vertex_groups)} groups")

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
        if o.type == 'MESH' and o is not human:
            bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
