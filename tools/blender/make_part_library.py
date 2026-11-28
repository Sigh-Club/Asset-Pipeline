#!/usr/bin/env python3
"""make_part_library.py — build the unit's named elements as separate parts.

The generated sheet is a specification: it names the helm, cheek plate, cuirass,
pauldron, backpack, belt, servo-ring and a suppressed box-magazine autorifle, and gives
the palette (Forge Blue #304860, Deep Blue #486078, Acid Gold #D4AF37) and the height
(1.80 m). This script builds each of those as its own part at the measured budget, so any
unit can be assembled from the library — including units Gemini never drew.

Each part is exported as its own GLB plus a manifest entry, ready for the assembler.

Usage:
  blender -b --python make_part_library.py -- --out out/parts [--unit line_infantry]
"""
import bpy, bmesh, json, math, os, sys

PALETTE = {"forge_blue": (48, 72, 96), "deep_blue": (72, 96, 120), "acid_gold": (212, 175, 55),
           "gunmetal": (38, 41, 46), "visor": (232, 226, 200)}

BUDGETS = {"helm": 950, "pauldron": 300, "cuirass": 1000, "backpack": 310, "belt": 200,
           "servo_ring": 120, "boot": 160, "glove": 120, "knee": 120,
           "rifle_suppressed": 200}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"out": "/tmp/parts", "unit": "line_infantry"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def mat(name):
    rgb = PALETTE[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (rgb[0]/255, rgb[1]/255, rgb[2]/255, 1)
    b.inputs["Metallic"].default_value = 0.25 if name != "visor" else 0.6
    b.inputs["Roughness"].default_value = 0.55 if name != "visor" else 0.15
    return m


def box(name, size, loc, m, rot=(0, 0, 0), taper=None):
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    if taper:
        for v in bm.verts:
            if v.co.z > 0:
                v.co.x *= taper[0]; v.co.y *= taper[1]
    bm.to_mesh(me); bm.free()
    ob.location = loc; ob.rotation_euler = rot
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.use_smooth = False
    return ob


def cyl(name, r1, r2, depth, loc, m, seg=10, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r1, radius2=r2, depth=depth)
    bm.to_mesh(me); bm.free()
    ob.location = loc; ob.rotation_euler = rot
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.use_smooth = False
    return ob


def join(parts, name):
    bpy.ops.object.select_all(action='DESELECT')
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    return ob


# ---------------------------------------------------------------- part builders
def build_helm():
    """Faceted full-face helm with a warm-white visor slit and faceted cheek plates."""
    blue, gold, vis = mat("forge_blue"), mat("acid_gold"), mat("visor")
    p = []
    p.append(cyl("helm_shell", 0.135, 0.115, 0.20, (0, 0, 0.10), blue, seg=10))
    p.append(box("helm_brow", (0.24, 0.10, 0.045), (0, -0.09, 0.145), blue, taper=(0.92, 0.9)))
    p.append(box("visor_slit", (0.19, 0.045, 0.028), (0, -0.115, 0.115), vis))
    p.append(box("face_plate", (0.20, 0.075, 0.075), (0, -0.10, 0.055), blue, taper=(0.9, 0.9)))
    for s in (-1, 1):
        p.append(box(f"cheek_{s}", (0.045, 0.09, 0.09), (0.105*s, -0.055, 0.05), blue,
                     rot=(0, math.radians(12*s), 0)))
    p.append(box("crest_strip", (0.035, 0.13, 0.02), (0, 0.01, 0.205), gold))
    return join(p, "helm")


def build_pauldron(side):
    """Block pauldron with a rim and the chevron-cog stamp."""
    blue, gold = mat("forge_blue"), mat("acid_gold")
    p = []
    p.append(box(f"pauldron_{side}", (0.20, 0.22, 0.09), (0, 0, 0), blue,
                 rot=(0, math.radians(18*side), 0), taper=(0.9, 0.92)))
    p.append(box(f"pauldron_rim_{side}", (0.21, 0.23, 0.025), (0, 0, -0.055), gold,
                 rot=(0, math.radians(18*side), 0)))
    p.append(box(f"stamp_{side}", (0.06, 0.06, 0.012), (0.04*side, -0.09, 0.045), gold))
    return join(p, f"pauldron_{side}")


def build_cuirass():
    """Segmented cuirass: three overlapping front plates, a back plate and a collar."""
    blue, deep, gold = mat("forge_blue"), mat("deep_blue"), mat("acid_gold")
    p = []
    for i, (dz, w, h) in enumerate(((0.16, 0.34, 0.13), (0.03, 0.36, 0.12), (-0.10, 0.33, 0.11))):
        p.append(box(f"cuirass_front_{i}", (w, 0.11, h), (0, -0.075, dz), blue, taper=(0.96, 0.96)))
    p.append(box("cuirass_back", (0.34, 0.10, 0.34), (0, 0.085, 0.03), deep, taper=(0.95, 0.95)))
    p.append(box("collar", (0.20, 0.15, 0.06), (0, 0, 0.235), blue, taper=(0.82, 0.85)))
    p.append(box("stencil_plate", (0.14, 0.02, 0.05), (0, -0.135, 0.10), gold))
    for s in (-1, 1):
        p.append(box(f"strap_{s}", (0.06, 0.20, 0.04), (0.10*s, 0, 0.245), deep))
    return join(p, "cuirass")


def build_backpack():
    """Box ammunition backpack with lid and side canisters."""
    deep, gold = mat("deep_blue"), mat("acid_gold")
    p = []
    p.append(box("pack_body", (0.30, 0.16, 0.34), (0, 0, 0), deep, taper=(0.94, 0.96)))
    p.append(box("pack_lid", (0.31, 0.17, 0.05), (0, 0, 0.19), deep, taper=(0.9, 0.9)))
    p.append(box("pack_strap", (0.33, 0.02, 0.05), (0, -0.005, 0.06), gold))
    for s in (-1, 1):
        p.append(cyl(f"canister_{s}", 0.045, 0.045, 0.20, (0.10*s, 0.10, 0.0), gold, seg=8))
    return join(p, "backpack")


def build_belt():
    """Belt with a stamped plate and two pouches."""
    deep, gold = mat("deep_blue"), mat("acid_gold")
    p = []
    p.append(box("belt", (0.33, 0.22, 0.06), (0, 0, 0), deep))
    p.append(box("belt_plate", (0.09, 0.03, 0.05), (0, -0.115, 0), gold))
    for s in (-1, 1):
        p.append(box(f"pouch_{s}", (0.08, 0.06, 0.11), (0.11*s, -0.12, -0.07), deep,
                     taper=(0.9, 0.9)))
    return join(p, "belt")


def build_servo_ring():
    """The exposed waist servo-ring: a ring with segment blocks."""
    gold = mat("acid_gold")
    p = [cyl("servo_ring", 0.19, 0.19, 0.035, (0, 0, 0), gold, seg=14)]
    for i in range(6):
        a = math.radians(60 * i)
        p.append(box(f"servo_seg_{i}", (0.045, 0.045, 0.055),
                     (0.19*math.sin(a), -0.19*math.cos(a), 0), gold, rot=(0, 0, a)))
    return join(p, "servo_ring")


def build_boot():
    blue, gun = mat("forge_blue"), mat("gunmetal")
    p = [box("boot", (0.16, 0.28, 0.14), (0, 0, 0), blue),
         box("boot_toe", (0.15, 0.11, 0.09), (0, -0.18, -0.025), gun, taper=(0.85, 0.9)),
         box("boot_shin", (0.15, 0.14, 0.12), (0, 0.02, 0.12), blue, taper=(1.1, 1.05))]
    return join(p, "boot")


def build_glove():
    gun, gold = mat("gunmetal"), mat("acid_gold")
    p = [box("glove", (0.085, 0.11, 0.10), (0, 0, 0), gun),
         box("knuckle", (0.09, 0.05, 0.035), (0, -0.045, 0.035), gold)]
    return join(p, "glove")


def build_knee():
    blue = mat("forge_blue")
    p = [box("knee", (0.15, 0.09, 0.11), (0, 0, 0), blue, taper=(0.9, 0.9)),
         box("knee_rim", (0.16, 0.05, 0.03), (0, -0.05, -0.04), blue)]
    return join(p, "knee")


def build_rifle_suppressed():
    """Suppressed box-magazine autorifle — what the sheet specifies, not a drum."""
    gun, deep, gold = mat("gunmetal"), mat("deep_blue"), mat("acid_gold")
    p = []
    p.append(box("receiver", (0.07, 0.30, 0.09), (0, 0.0, 0), gun))
    p.append(box("rail", (0.04, 0.22, 0.015), (0, 0.02, 0.055), gun))
    p.append(box("optic", (0.045, 0.10, 0.045), (0, 0.03, 0.085), gun))
    p.append(box("handguard", (0.065, 0.16, 0.07), (0, 0.23, -0.005), deep))
    for i in range(3):
        p.append(box(f"slot_{i}", (0.07, 0.02, 0.025), (0, (0.18 + i*0.045), -0.005), gun))
    p.append(cyl("suppressor", 0.030, 0.030, 0.20, (0, 0.41, 0), gun, seg=8,
                 rot=(math.radians(90), 0, 0)))
    p.append(box("mag", (0.05, 0.07, 0.15), (0, -0.03, -0.11), deep, taper=(0.9, 0.95)))
    p.append(box("grip", (0.04, 0.055, 0.11), (0, -0.10, -0.09), gun, rot=(math.radians(14), 0, 0)))
    p.append(box("stock", (0.05, 0.13, 0.07), (0, -0.20, -0.01), deep, taper=(0.9, 0.9)))
    p.append(box("butt", (0.055, 0.02, 0.08), (0, -0.27, -0.01), gun))
    p.append(box("trigger_guard", (0.03, 0.06, 0.012), (0, -0.055, -0.075), gold))
    return join(p, "rifle_suppressed")


BUILDERS = {
    "helm": lambda: [build_helm()],
    "pauldron": lambda: [build_pauldron(1), build_pauldron(-1)],
    "cuirass": lambda: [build_cuirass()],
    "backpack": lambda: [build_backpack()],
    "belt": lambda: [build_belt()],
    "servo_ring": lambda: [build_servo_ring()],
    "boot": lambda: [build_boot()],
    "glove": lambda: [build_glove()],
    "knee": lambda: [build_knee()],
    "rifle_suppressed": lambda: [build_rifle_suppressed()],
}


def main():
    a = args()
    out = a["out"]
    os.makedirs(out, exist_ok=True)
    manifest = {"unit": a["unit"], "height_m": 1.80,
                "palette": {k: "#%02X%02X%02X" % v for k, v in PALETTE.items()},
                "parts": []}
    for name, build in BUILDERS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        objs = build()
        for ob in objs:
            tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
            budget = BUDGETS.get(name, 400)
            status = "OK" if tris <= budget else "OVER"
            path = os.path.join(out, f"{ob.name}.glb")
            bpy.ops.object.select_all(action='DESELECT')
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
            manifest["parts"].append({"name": ob.name, "file": os.path.basename(path),
                                      "tris": tris, "budget": budget, "status": status})
            print(f"[part] {ob.name:<18} {tris:>4} tris (budget {budget:>4}) {status}")
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    total = sum(p["tris"] for p in manifest["parts"])
    print(f"[library] {len(manifest['parts'])} parts, {total} tris total, "
          f"{sum(1 for p in manifest['parts'] if p['status'] == 'OK')} within budget")
    print(f"[ok] {out}/manifest.json")


if __name__ == "__main__":
    main()
