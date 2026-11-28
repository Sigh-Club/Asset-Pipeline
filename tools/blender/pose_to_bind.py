#!/usr/bin/env python3
"""pose_to_bind.py — normalise a posed reconstruction into an A-pose bind mesh.

The AI-3D vendors are explicit about the requirement: generate in A/T-pose with limbs
separated, because "touching or intersecting geometry can make automatic rigging and
weight painting fail" (Meshy help centre). Our concept sheet is a dynamic action pose
with the arms wrapped around a rifle, so the reconstruction inherits that pose and cannot
be rigged or equipped properly.

The documented remedy for a posed scan or AI mesh is pose-to-bind: rig it, pose it to a
neutral A-pose, bake that pose into the mesh, then rig it properly. That is what this
script does, in that order.

Usage:
  blender -b --python pose_to_bind.py -- --unit rigged.glb --out out/apose.glb \
      [--arm-down 55] [--arm-out 25]
"""
import bpy, math, os, sys
from mathutils import Vector, Euler


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/apose.glb", "arm_down": 55.0, "arm_out": 25.0}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["arm_down"] = float(a["arm_down"]); a["arm_out"] = float(a["arm_out"])
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    body = [o for o in bpy.context.scene.objects
            if o.type == 'MESH' and 'weapon' not in o.name.lower()][0]
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]

    # drop any weapon: the bind body is weaponless
    for o in list(bpy.context.scene.objects):
        if o.type == 'MESH' and 'weapon' in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)

    bpy.context.view_layer.objects.active = arm
    arm.data.pose_position = 'POSE'
    bpy.context.view_layer.update()

    # A-pose: arms down and out from the chest, forearms straightened
    down = math.radians(a["arm_down"])
    out = math.radians(a["arm_out"])
    posed = []
    for side, sgn in (("L", 1), ("R", -1)):
        for part, extra in (("upperarm", 0.0), ("forearm", 0.0)):
            name = f"{part}_{side}"
            pb = arm.pose.bones.get(name)
            if pb is None:
                continue
            pb.rotation_mode = 'XYZ'
            # rotate about the local X (swing down) and Z (spread out)
            pb.rotation_euler = Euler((down + extra, 0.0, sgn * out), 'XYZ')
            posed.append(name)
    bpy.context.view_layer.update()
    print(f"[pose] rotated {posed} by {a['arm_down']} down / {a['arm_out']} out")

    # bake the pose into the mesh: apply the armature deformation, then drop the rig
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    for m in [m for m in body.modifiers if m.type == 'ARMATURE']:
        bpy.ops.object.modifier_apply(modifier=m.name)
    print("[pose] armature deformation applied to the mesh")

    for o in list(bpy.context.scene.objects):
        if o.type == 'ARMATURE':
            bpy.data.objects.remove(o, do_unlink=True)
    for vg in list(body.vertex_groups):
        body.vertex_groups.remove(vg)

    # origin at the feet, centred
    bpy.context.view_layer.update()
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in body.data.vertices:
        w = body.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    for v in body.data.vertices:
        v.co.x -= (mn.x + mx.x) / 2
        v.co.z -= (mn.z + mx.z) / 2
        v.co.y -= mn.y
    bpy.context.view_layer.update()
    print(f"[pose] {sum(len(p.vertices)-2 for p in body.data.polygons)} tris, "
          f"{body.dimensions.z:.2f} m tall, weaponless A-pose")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.2f} MB)")


if __name__ == "__main__":
    main()
