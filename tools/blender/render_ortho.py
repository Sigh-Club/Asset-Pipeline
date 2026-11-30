#!/usr/bin/env python3
"""render_ortho.py — orthographic front/side/back plates of a GLB, for checking kit placement.

  blender -b --python render_ortho.py -- model.glb out_prefix [frame]
"""
import bpy, math, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return (argv[0] if argv else "/tmp/m.glb",
            argv[1] if len(argv) > 1 else "/tmp/ortho",
            int(argv[2]) if len(argv) > 2 else 1)


def main():
    src, prefix, frame = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if arm:
        arm[0].data.pose_position = 'POSE'
        # with 31 NLA tracks all active the stack blends into a mangled pose. For an asset
        # review render we want the rest pose, so mute them unless a clip was named.
        ad = arm[0].animation_data
        if ad:
            ad.action = None
            for t in ad.nla_tracks:
                t.mute = True
                for st in t.strips:
                    st.mute = True
        # reset every bone to identity: muting NLA is not enough, a leftover action or a
        # posed basis still deforms the mesh and made the rest render look bent
        for pb in arm[0].pose.bones:
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
            pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
    bpy.context.scene.frame_set(frame)

    # the glTF importer adds an Icosphere bone-display helper (a 2 m sphere at the origin).
    # It is not in the file; including it inflates framing and light energy and blows out
    # every render of a rigged unit.
    # exclude only the importer's Icosphere helper: filtering on vertex groups dropped
    # unskinned armour shells entirely, which emptied the framing
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    pts = []
    for o in meshes:
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) * 0.5
    size = max(hi.z - lo.z, hi.x - lo.x, hi.y - lo.y)

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 24
    sc.render.resolution_x = 520
    sc.render.resolution_y = 760
    sc.render.film_transparent = True
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0.0

    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = size * 1.15
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    for i, (loc, rot) in enumerate((
            ((ctr.x, ctr.y - size * 4, ctr.z), (math.radians(90), 0, 0)),
            ((ctr.x - size * 4, ctr.y, ctr.z), (math.radians(90), 0, math.radians(-90))),
            ((ctr.x, ctr.y + size * 4, ctr.z), (math.radians(90), 0, math.radians(180))),
    )):
        cam.location = loc
        cam.rotation_euler = rot
        # a 1.8 m subject lit from ~4 m: 250 W key and 90 W fill at this distance give a
        # neutral read without clipping the palette
        # a fixed studio rig calibrated for a 1.8 m subject at ~4 m. Scaling energy by
        # size*size blew every pale palette out to white.
        for e in ((ctr + Vector((2, -3, 3)), 180.0),
                  (ctr + Vector((-2.5, -1.5, 1)), 60.0)):
            ld = bpy.data.lights.new("L", 'AREA'); ld.energy = e[1]; ld.size = size
            lo_ = bpy.data.objects.new("L", ld); lo_.location = e[0]
            d = ctr - e[0]
            lo_.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
            sc.collection.objects.link(lo_)
        sc.render.filepath = f"{prefix}_{['front','side','back'][i]}.png"
        bpy.ops.render.render(write_still=True)
        print("OK", sc.render.filepath)


if __name__ == "__main__":
    main()
