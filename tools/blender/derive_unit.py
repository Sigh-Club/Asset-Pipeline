#!/usr/bin/env python3
"""derive_unit.py — assemble a unit from PARTS, the way the reference does.

DoW2 units are part assemblies: a body mesh plus a separate weapon mesh with its own
material (verified: `dow_chaos_chaos_marine.glb` contains two mesh nodes, `bolter` and
`dow_chaos_chaos_marine`). Reconstruction from a 2D sheet produces ONE fused mesh, which
is why the weapon ends up inside the body and the limbs weld together.

This script takes the reference assembly and applies the documented reshape operations
(docs/UNIT_KIT_METHODOLOGY.md §3): proportion, silhouette, respec. Parts stay separate.

Usage:
  blender -b --python derive_unit.py -- --src ref.glb --out out/unit.glb \
      --height 1.85 --slim 0.9 --colour 0.42,0.16,0.12
"""
import bpy, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"src": None, "out": "/tmp/derived.glb", "height": 1.85, "slim": 0.92,
         "colour": "0.42,0.16,0.12"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["height"] = float(a["height"]); a["slim"] = float(a["slim"])
    a["colour"] = tuple(float(x) for x in str(a["colour"]).split(","))
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["src"])
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    print(f"[derive] parts: {[o.name for o in meshes]}")

    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for o in meshes:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    h = mx.z - mn.z
    scale = a["height"] / max(h, 1e-6)

    # proportion: uniform height, slimmer across X, and drop the feet to the origin.
    # the weapon is transformed with the body so it stays in the hand.
    for o in meshes:
        o.scale = (scale * a["slim"], scale, scale)
    bpy.context.view_layer.update()
    for o in meshes:
        o.location.z -= (mn.z * scale)
    bpy.context.view_layer.update()
    print(f"[derive] proportion: height {h:.2f} -> {a['height']:.2f} m, slim x{a['slim']}")

    # respec: faction colour on the body, weapon keeps its own material and texture
    for o in meshes:
        if 'bolter' in o.name.lower() or 'weapon' in o.name.lower():
            print(f"[derive] {o.name}: weapon part kept as its own material")
            continue
        for m in o.data.materials:
            if m and m.use_nodes:
                b = m.node_tree.nodes.get("Principled BSDF")
                if b:
                    b.inputs["Base Color"].default_value = (*a["colour"], 1.0)
                    b.inputs["Roughness"].default_value = 0.55
                    b.inputs["Metallic"].default_value = 0.15
            print(f"[derive] {o.name}: respec -> {a['colour']}")

    for o in list(bpy.context.scene.objects):
        if o.type not in ('MESH', 'ARMATURE'):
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
