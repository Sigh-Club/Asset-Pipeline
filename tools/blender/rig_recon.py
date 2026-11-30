#!/usr/bin/env python3
"""rig_recon.py — bind the segmented reconstruction to our skeleton.

The reconstruction already reads as the concept and is already split into 12 body parts. What
it lacks is a rig. Weights are computed from distance to bone segments (two influences,
normalised), which is deterministic and works on meshes where heat weighting fails.

  blender -b --python rig_recon.py -- --recon recon.glb --rig rig.glb --out unit.glb
"""
import bpy, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

DEFORM = ["pelvis", "spine_01", "spine_02", "spine_03", "chest", "neck", "head",
          "clavicle_L", "upperarm_L", "lowerarm_L", "hand_L",
          "clavicle_R", "upperarm_R", "lowerarm_R", "hand_R",
          "thigh_L", "shin_L", "foot_L", "toe_L",
          "thigh_R", "shin_R", "foot_R", "toe_R"]


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"recon": None, "rig": None, "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def seg_dist(p, a, b):
    ab = b - a
    den = ab.dot(ab)
    t = 0.0 if den < 1e-9 else max(0.0, min(1.0, (p - a).dot(ab) / den))
    return (p - (a + ab * t)).length


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["recon"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    bj = cu.bind_joints(a["rig"])
    segs = {}
    for n in DEFORM:
        if n in bj:
            # joint positions come from the inverse bind matrices, not bone.matrix_local,
            # which is offset from the geometry in this file
            h = bj[n]
            # direction: toward the child joint if there is one, else straight down
            child = {"pelvis": "spine_01", "spine_01": "spine_02", "spine_02": "spine_03",
                     "spine_03": "chest", "chest": "neck", "neck": "head",
                     "clavicle_L": "upperarm_L", "upperarm_L": "lowerarm_L",
                     "lowerarm_L": "hand_L", "clavicle_R": "upperarm_R",
                     "upperarm_R": "lowerarm_R", "lowerarm_R": "hand_R",
                     "thigh_L": "shin_L", "shin_L": "foot_L", "foot_L": "toe_L",
                     "thigh_R": "shin_R", "shin_R": "foot_R", "foot_R": "toe_R"}.get(n)
            if child and child in bj:
                t = bj[child]
            else:
                t = h + Vector((0, 0, -0.10))
            segs[n] = (h, t)
    print(f"[rig] {len(segs)} bone segments from bind joints")

    total = 0
    for ob in meshes:
        for vg in list(ob.vertex_groups):
            ob.vertex_groups.remove(vg)
        groups = {n: ob.vertex_groups.new(name=n) for n in segs}
        for v in ob.data.vertices:
            p = ob.matrix_world @ v.co
            ds = sorted((seg_dist(p, *segs[n]), n) for n in segs)[:2]
            ws = [(1.0 / max(d, 1e-4) ** 2, n) for d, n in ds]
            tot = sum(w for w, _ in ws) or 1.0
            for w, n in ws:
                if w / tot > 0.02:
                    groups[n].add([v.index], w / tot, 'REPLACE')
        m = ob.modifiers.new("Armature", 'ARMATURE')
        m.object = arm
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        total += sum(len(p.vertices) - 2 for p in ob.data.polygons)
    print(f"[rig] bound {len(meshes)} parts, {total} tris")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
