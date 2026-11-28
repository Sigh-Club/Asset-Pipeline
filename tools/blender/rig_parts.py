#!/usr/bin/env python3
"""rig_parts.py — bind a part kit to the reference skeleton with rigid part weights.

This is the reference games' method: a unit is an assembly of parts attached at markers,
one material per draw call ("a unit is a kit, not a mesh",
docs/UNIT_KIT_METHODOLOGY.md §2). Each part is weighted 1.0 to a single bone, so limbs
move as rigid pieces and can never fuse into the torso.

Usage:
  blender -b --python rig_parts.py -- --blend parts.blend --rig site_bar.glb \
      --out out/unit_parts.glb
"""
import bpy, os, sys
from mathutils import Vector

# part name -> bone name on the 35-bone reference skeleton
BONE_OF = {
    "head": "head", "torso": "chest", "pelvis": "pelvis", "misc": "chest",
    "arm_l": "upperarm_L", "arm_r": "upperarm_R",
    "thigh_l": "thigh_L", "thigh_r": "thigh_R",
    "shin_l": "shin_L", "shin_r": "shin_R",
    "foot_l": "foot_L", "foot_r": "foot_R",
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"blend": None, "rig": None, "out": "/tmp/parts_rigged.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def bbox(objs):
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    return mn, mx


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["blend"])
    parts = [o for o in bpy.context.scene.objects
             if o.type == 'MESH' and not o.name.lower().startswith(("high", "source"))]
    for o in list(bpy.context.scene.objects):
        if o.type == 'MESH' and o not in parts:
            print(f"[rig] dropping non-part mesh {o.name} ({len(o.data.polygons)} faces)")
            bpy.data.objects.remove(o, do_unlink=True)

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    imported = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in imported if o.type == 'ARMATURE'][0]
    ref_meshes = [o for o in imported if o.type == 'MESH']

    u_mn, u_mx = bbox(parts)
    r_mn, r_mx = bbox(ref_meshes or [arm])
    scale = (u_mx.z - u_mn.z) / max(r_mx.z - r_mn.z, 1e-6)
    arm.scale = (scale, scale, scale)
    arm.location = (0, 0, u_mn.z - r_mn.z * scale)
    bpy.context.view_layer.update()
    print(f"[rig] fitted at scale {scale:.3f}")

    # neutral pose, keep actions for the clip export
    ref_actions = list(bpy.data.actions)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
        pb.custom_shape = None
    arm.data.display_type = 'OCTAHEDRAL'

    for o in ref_meshes:
        bpy.data.objects.remove(o, do_unlink=True)

    # rigid part weights: each part -> one bone, weight 1.0
    bound = 0
    for o in parts:
        bone = BONE_OF.get(o.name)
        if bone is None or bone not in arm.data.bones:
            print(f"[rig] {o.name}: no bone mapping, skipped")
            continue
        for vg in list(o.vertex_groups):
            o.vertex_groups.remove(vg)
        vg = o.vertex_groups.new(name=bone)
        vg.add(range(len(o.data.vertices)), 1.0, 'REPLACE')
        mod = o.modifiers.new("Armature", 'ARMATURE')
        mod.object = arm
        o.parent = arm
        o.matrix_parent_inverse = arm.matrix_world.inverted()
        bound += 1
        print(f"[rig] {o.name} -> {bone} (rigid, {len(o.data.vertices)} verts)")
    print(f"[rig] bound {bound}/{len(parts)} part(s)")

    # attach the reference clips
    if ref_actions:
        arm.animation_data_create()
        for act in ref_actions:
            try:
                tr = arm.animation_data.nla_tracks.new()
                tr.name = act.name
                tr.strips.new(act.name, int(act.frame_range[0]), act)
            except Exception:
                pass
        print(f"[rig] attached {len(ref_actions)} clip(s)")

    for o in list(bpy.data.objects):
        if o is arm or o in parts:
            continue
        bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] exported {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
