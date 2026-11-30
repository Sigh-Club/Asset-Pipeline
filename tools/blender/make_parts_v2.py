#!/usr/bin/env python3
"""make_parts_v2.py — the kit rebuilt as station-table lofts.

Measured on the old kit: cuirass silhouette solidity 0.99 with 9 contour points and 0% of
edges in the 5-35 degree band. That is a box with its corners knocked off - the metric and the
eye agree. Each part here starts from a table of (z, half-width, half-depth, exponent, front
offset) and layers the features that make plate read as plate: rim, lames, ridge, collar.

  blender -b --python make_parts_v2.py -- --out /opt/ioa/out/parts
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import formlib as F

PALETTE = {
    "forge_blue": (0.188, 0.282, 0.376),
    "deep_blue": (0.282, 0.376, 0.471),
    "acid_gold": (0.831, 0.686, 0.216),
    "gunmetal": (0.149, 0.161, 0.180),
    "visor": (0.910, 0.886, 0.784),
}


def mat(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*PALETTE[name], 1.0)
    b.inputs["Roughness"].default_value = 0.35 if name == "acid_gold" else 0.62
    b.inputs["Metallic"].default_value = 1.0 if name in ("acid_gold", "gunmetal") else 0.0
    return m


def make(name, stations, segs=14, features=(), bevel=0.008, material="forge_blue"):
    bm = bmesh.new()
    rings = F.loft(bm, stations, segs)
    for feat in features:
        kind = feat[0]
        if kind == "rim":
            F.add_rim(bm, rings, *feat[1:])
        elif kind == "ridge":
            F.add_ridge(bm, rings, *feat[1:])
        elif kind == "lame":
            F.add_lame(bm, *feat[1:])
    F.bevel_silhouette(bm, bevel)
    ob, tris = F.finish(bm, name, mat(material))
    return ob, tris


def build_helm():
    """Five stations from jaw to crown, tapering; brow ridge; cheek plates; visor slit."""
    stations = [
        {"z": 0.00, "a": 0.108, "b": 0.118, "n": 2.9},
        {"z": 0.055, "a": 0.118, "b": 0.128, "n": 2.7, "front": 0.004},
        {"z": 0.115, "a": 0.122, "b": 0.134, "n": 2.6, "front": 0.008},
        {"z": 0.190, "a": 0.112, "b": 0.122, "n": 2.5},
        {"z": 0.250, "a": 0.082, "b": 0.092, "n": 2.4},
        {"z": 0.275, "a": 0.048, "b": 0.056, "n": 2.3},
    ]
    ob, tris = make("helm_v2", stations, 16, features=[("rim", 0.010, 0.012),
                                                       ("ridge", 0.016, 'front')])
    # cheek plates as separate angled shells: the silhouette break the sheet calls for
    bm = bmesh.new()
    F.loft(bm, [{"z": 0.02, "a": 0.030, "b": 0.052, "n": 3.0},
                {"z": 0.075, "a": 0.034, "b": 0.058, "n": 3.0},
                {"z": 0.125, "a": 0.030, "b": 0.050, "n": 3.0}], 8)
    F.bevel_silhouette(bm, 0.005)
    cheek, t2 = F.finish(bm, "helm_cheek", mat("gunmetal"))
    cheek.location = (0.088, -0.030, 0.0)
    return ob, tris + t2, [cheek]


def build_cuirass():
    """The table from the hard-surface review: waist 0.145 half-width, chest peak 0.190,
    collar 0.110, with a breastplate ridge and three fauld tiers."""
    stations = [
        {"z": 0.00, "a": 0.145, "b": 0.105, "n": 3.0},
        {"z": 0.12, "a": 0.150, "b": 0.110, "n": 2.8, "front": 0.005},
        {"z": 0.26, "a": 0.175, "b": 0.130, "n": 2.6, "front": 0.015},
        {"z": 0.38, "a": 0.190, "b": 0.150, "n": 2.5, "front": 0.025},
        {"z": 0.46, "a": 0.170, "b": 0.130, "n": 2.8, "front": 0.015},
        {"z": 0.50, "a": 0.110, "b": 0.095, "n": 2.4},
    ]
    ob, tris = make("cuirass_v2", stations, 16, features=[("ridge", 0.020, 'front'),
                                                          ("rim", 0.008, 0.010)])
    extra = []
    for i, (w, h, dz) in enumerate(((0.150, 0.055, -0.010), (0.158, 0.052, -0.062),
                                    (0.165, 0.050, -0.112))):
        bm = bmesh.new()
        F.loft(bm, [{"z": 0.0, "a": w, "b": 0.098, "n": 2.9},
                    {"z": h * 0.6, "a": w * 0.99, "b": 0.096, "n": 2.9},
                    {"z": h, "a": w * 1.02, "b": 0.094, "n": 2.9}], 14)
        F.bevel_silhouette(bm, 0.006)
        f, t = F.finish(bm, f"fauld_{i}", mat("deep_blue"))
        f.location = (0, 0, dz)
        extra.append(f)
        tris += t
    return ob, tris, extra


def build_pauldron():
    """Dome with outward flare, a rim, two lames and a top ridge."""
    stations = [
        {"z": 0.00, "a": 0.086, "b": 0.092, "n": 2.7},
        {"z": 0.035, "a": 0.096, "b": 0.102, "n": 2.6},
        {"z": 0.075, "a": 0.104, "b": 0.108, "n": 2.5, "flare": 0.06},
        {"z": 0.115, "a": 0.092, "b": 0.096, "n": 2.5, "flare": 0.10},
        {"z": 0.145, "a": 0.062, "b": 0.068, "n": 2.4},
    ]
    ob, tris = make("pauldron_v2", stations, 14, features=[("rim", 0.010, 0.012),
                                                           ("ridge", 0.010, 'top')])
    extra = []
    for i, (w, dz) in enumerate(((0.082, -0.040), (0.068, -0.082))):
        bm = bmesh.new()
        F.add_lame(bm, Vector((0, 0, 0)), w, w * 1.04, 0.038, 2.6, 12)
        F.bevel_silhouette(bm, 0.005)
        f, t = F.finish(bm, f"pauldron_lame_{i}", mat("deep_blue"))
        f.location = (0, 0, dz)
        extra.append(f)
        tris += t
    return ob, tris, extra


def build_backpack():
    stations = [
        {"z": 0.00, "a": 0.150, "b": 0.090, "n": 3.4},
        {"z": 0.10, "a": 0.158, "b": 0.098, "n": 3.4},
        {"z": 0.26, "a": 0.158, "b": 0.098, "n": 3.4},
        {"z": 0.34, "a": 0.140, "b": 0.086, "n": 3.2},
        {"z": 0.38, "a": 0.110, "b": 0.070, "n": 3.0},
    ]
    return (*make("backpack_v2", stations, 14, features=[("rim", 0.008, 0.010)],
                  bevel=0.006, material="deep_blue"), [])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = argv[argv.index("--out") + 1] if "--out" in argv else "/tmp/parts_v2"
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    manifest = []
    for fn in (build_helm, build_cuirass, build_pauldron, build_backpack):
        main_ob, tris, extra = fn()
        name = main_ob.name
        # join the primary volume with its lames/plates so a part is one mesh
        # Do NOT join the lames/faulds into the primary volume: joining inflates the
        # bounding box, and the assembler scales a part by its bbox, so the whole piece got
        # oversized. Extras are exported alongside as their own parts instead.
        for ob in extra:
            ob.hide_set(False)
        bpy.ops.object.select_all(action='DESELECT')
        for ob in extra:
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            epath = os.path.join(out, f"{name}_{ob.name}.glb")
            bpy.ops.export_scene.gltf(filepath=epath, export_format='GLB', use_selection=True)
            ob.hide_set(True)
        bpy.ops.object.select_all(action='DESELECT')
        main_ob.select_set(True)
        bpy.context.view_layer.objects.active = main_ob
        path = os.path.join(out, f"{name}.glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
        final_tris = sum(len(p.vertices) - 2 for p in main_ob.data.polygons)
        dim = main_ob.dimensions
        manifest.append({"part": name, "tris": final_tris,
                         "size_mm": [round(v * 1000) for v in dim]})
        print(f"[v2] {name:16s} {final_tris:5d} tris  "
              f"{dim.x*1000:.0f}x{dim.y*1000:.0f}x{dim.z*1000:.0f} mm")

    json.dump(manifest, open(os.path.join(out, "manifest_v2.json"), "w"), indent=2)
    print(f"[v2] {len(manifest)} parts -> {out}")


if __name__ == "__main__":
    main()
