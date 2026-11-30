#!/usr/bin/env python3
"""flatten_materials.py — replace a patchy texture projection with flat palette colour.

A 2008 RTS unit is flat colour plus baked AO, not a photographic projection. The segmented
reconstruction carries a projected concept texture that resolves into dark blotches at the
seams; flat palette per part is both more faithful to the era and cleaner at 216 px.

  blender -b --python flatten_materials.py -- --unit unit.glb --out unit_flat.glb
"""
import bpy, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# part name fragment -> palette colour, following the sheet's own scheme
SCHEME = [
    ("head",   (0.188, 0.282, 0.376), 0.55),   # helm: forge blue
    ("torso",  (0.188, 0.282, 0.376), 0.60),   # cuirass
    ("pelvis", (0.149, 0.161, 0.180), 0.62),   # belt / gunmetal
    ("arm",    (0.282, 0.376, 0.471), 0.62),   # sleeves: deep blue
    ("thigh",  (0.282, 0.376, 0.471), 0.62),
    ("shin",   (0.282, 0.376, 0.471), 0.62),
    ("foot",   (0.149, 0.161, 0.180), 0.70),   # boots: gunmetal
    ("misc",   (0.149, 0.161, 0.180), 0.65),
]


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_flat.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def mat(name, rgb, rough):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    return m


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    for ob in meshes:
        rgb, rough = (0.282, 0.376, 0.471), 0.62
        for frag, c, r in SCHEME:
            if frag in ob.name.lower():
                rgb, rough = c, r
                break
        ob.data.materials.clear()
        ob.data.materials.append(mat(f"flat_{ob.name}", rgb, rough))
        # drop any image texture so the flat colour is what renders
        for m in ob.data.materials:
            for n in list(m.node_tree.nodes):
                if n.type == 'TEX_IMAGE':
                    m.node_tree.nodes.remove(n)
    print(f"[flat] {len(meshes)} parts recoloured with flat palette")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
