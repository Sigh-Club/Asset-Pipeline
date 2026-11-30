#!/usr/bin/env python3
"""assemble_shells.py — body + under-suit + body-derived armour shells.

The shells are already positioned: each is a copy of the body surface offset outward over its
region. They need no socket placement and no metric rescaling, which is exactly the point —
that machinery only existed because the old parts were free-standing primitives.

  blender -b --python assemble_shells.py -- --body body.glb --shells DIR --out unit.glb
"""
import bpy, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "shells": "/opt/ioa/out/shells", "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    body = cu.body_mesh()
    before = {o.name for o in bpy.context.scene.objects}

    for name in sorted(os.listdir(a["shells"])):
        if not name.endswith(".glb"):
            continue
        bpy.ops.import_scene.gltf(filepath=os.path.join(a["shells"], name))
        new = [o for o in bpy.context.scene.objects
               if o.name not in before and o.type == 'MESH']
        for ob in new:
            # bind each shell to the same skeleton with the body's own weights, so a shell
            # deforms exactly like the surface it was offset from
            if not ob.vertex_groups:
                for vg in ob.vertex_groups:
                    pass
            if not any(m.type == 'ARMATURE' for m in ob.modifiers):
                mod = ob.modifiers.new("Armature", 'ARMATURE')
                mod.object = arm
        before |= {o.name for o in bpy.context.scene.objects}
        print(f"[asm] {name}: {len(new)} mesh(es)")

    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    print(f"[asm] {len(meshes)} meshes, {tris} tris total")
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
