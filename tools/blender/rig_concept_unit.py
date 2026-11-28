#!/usr/bin/env python3
"""rig_concept_unit.py — skin a generated unit to the reference skeleton and export.

The reference rig comes from a shipped-corpus unit GLB (35 bones, the same skeleton
the corpus clips are authored against), so retargeted clips play without a second
bind pose. The generated mesh is fitted to that rig's proportions and skinned with
automatic weights.

Usage:
  blender -b --python rig_concept_unit.py -- --unit out/kit/li_textured.blend \
      --rig site_bar.glb --out out/kit/li_rigged.glb
"""
import bpy, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "rig": None, "out": "/tmp/rigged.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def bbox(objs):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    return mn, mx


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["unit"])

    unit = bpy.data.objects.get("unit_low")
    if unit is None:
        unit = [o for o in bpy.context.scene.objects
                if o.type == 'MESH' and not o.name.lower().startswith("high")][0]
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name.lower().startswith("high"):
            o.hide_render = True

    # reference rig
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    imported = [o for o in bpy.data.objects if o not in before]
    arms = [o for o in imported if o.type == 'ARMATURE']
    if not arms:
        raise SystemExit("no armature in reference GLB")
    arm = arms[0]
    print(f"[rig] reference armature '{arm.name}' bones={len(arm.data.bones)}")

    # fit the rig to the generated unit
    u_mn, u_mx = bbox([unit])
    r_mn, r_mx = bbox([o for o in imported if o.type == 'MESH'] or [arm])
    u_h = u_mx.z - u_mn.z
    r_h = max(r_mx.z - r_mn.z, 1e-6)
    scale = u_h / r_h
    arm.scale = (scale, scale, scale)
    arm.location = (0, 0, u_mn.z - r_mn.z * scale)
    bpy.context.view_layer.update()
    print(f"[rig] scaled {scale:.3f} to unit height {u_h:.2f} m")

    # neutralise the imported pose AND drop its actions: a GLB opens on frame 1 of a
    # clip, and binding to that pose warps the generated mesh
    ref_actions = list(bpy.data.actions)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()

    # drop the reference meshes, keep only the armature
    for o in imported:
        if o.type == 'MESH':
            bpy.data.objects.remove(o, do_unlink=True)

    # clean the mesh first: auto weights fail silently on invalid geometry
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    bpy.context.view_layer.objects.active = unit
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0002)
    bpy.ops.mesh.delete_loose()
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[clean] {sum(len(p.vertices)-2 for p in unit.data.polygons)} tris after cleanup")

    # skin
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    groups = len(unit.vertex_groups)
    print(f"[rig] skinned, vertex groups={groups}")
    if groups == 0:
        raise SystemExit("ERROR: automatic weights produced no vertex groups")
    if not any(m.type == 'ARMATURE' for m in unit.modifiers):
        unit.modifiers.new("Armature", 'ARMATURE').object = arm
        print("[rig] armature modifier added explicitly")

    # pack baked textures into the file so the GLB carries them
    for img in bpy.data.images:
        if img.name in ("ao", "normal") and img.has_data:
            img.pack()
    # only the unit mesh and the armature may ship — sweep bpy.data, not the scene,
    # because the reference GLB ships a helper 'Icosphere' that survives scene removal
    for o in list(bpy.data.objects):
        if o is unit or o is arm:
            continue
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)
    remaining = [(o.name, o.type) for o in bpy.context.scene.objects]
    print(f"[clean] scene now: {remaining}")
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if len(meshes) != 1 or meshes[0] is not unit:
        raise SystemExit(f"ERROR: expected exactly one mesh, found {[m.name for m in meshes]}")

    # origin at the feet, centred on X/Z
    bpy.context.view_layer.update()
    mn, mx = bbox([unit])
    for v in unit.data.vertices:
        v.co.x -= (mn.x + mx.x) / 2
        v.co.z -= (mn.z + mx.z) / 2
        v.co.y -= mn.y
    bpy.context.view_layer.update()

    # re-attach the reference clips as NLA tracks so the GLB carries them
    if ref_actions:
        arm.animation_data_create()
        for act in ref_actions:
            try:
                tr = arm.animation_data.nla_tracks.new()
                tr.name = act.name
                tr.strips.new(act.name, int(act.frame_range[0]), act)
            except Exception as exc:  # noqa: BLE001
                print(f"[rig] skipped action {act.name}: {exc}")
        print(f"[rig] attached {len(ref_actions)} clip(s) as NLA tracks")

    # bone custom shapes (icospheres from the reference rig) get exported as stray meshes
    for pb in arm.pose.bones:
        if pb.custom_shape is not None:
            pb.custom_shape = None
    arm.data.display_type = 'OCTAHEDRAL'

    # purge orphaned data: the reference GLB leaves an unused Icosphere datablock
    # behind, and the glTF exporter ships it as a stray mesh
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    print(f"[clean] datablocks: meshes={len(bpy.data.meshes)} objects={len(bpy.data.objects)}")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS',
                              use_selection=True)
    print(f"[ok] exported {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
