#!/usr/bin/env python3
"""make_rifle.py — build our own drum-magazine rifle from the concept sheet.

The IoA line-infantry sheet shows a modern bullpup-pattern rifle: long receiver with a
top rail, a large cylindrical drum magazine under the receiver, a slotted barrel shroud
and a rear stock. This script models it from scratch to the measured weapon budget
(gun median 190 tris, max 432 in the shipped corpus) — flat-shaded, hard-surface, two
materials (dark metal, polymer).

Usage:
  blender -b --python make_rifle.py -- --out out/rifle.glb [--length 0.78]
"""
import bpy, bmesh, math, os, sys


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"out": "/tmp/rifle.glb", "length": 0.78}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["length"] = float(a["length"])
    return a


def mat(name, rgb, metal, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    return m


def box(name, size, loc, m, rot=(0, 0, 0), taper=None, bevel=0.0):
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
    if bevel > 0:
        b = ob.modifiers.new("bev", 'BEVEL'); b.width = bevel; b.segments = 1
    return ob


def cyl(name, r, depth, loc, m, seg=8, rot=(0, 0, 0), bevel=0.0):
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r, radius2=r, depth=depth)
    bm.to_mesh(me); bm.free()
    ob.location = loc; ob.rotation_euler = rot
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.use_smooth = False
    if bevel > 0:
        b = ob.modifiers.new("bev", 'BEVEL'); b.width = bevel; b.segments = 1
    return ob


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    L = a["length"]
    s = L / 0.78

    metal = mat("gun_metal", (0.055, 0.058, 0.065), 0.85, 0.38)
    poly = mat("gun_polymer", (0.045, 0.048, 0.055), 0.10, 0.72)

    parts = []
    # receiver: long body with a top rail, the dominant mass in the sheet
    parts.append(box("receiver", (0.075*s, 0.40*s, 0.085*s), (0, 0.02*s, 0), metal))
    parts.append(box("rail", (0.040*s, 0.34*s, 0.018*s), (0, 0.03*s, 0.050*s), metal))
    for i in range(3):  # rail notches read at sprite scale
        parts.append(box(f"rail_notch_{i}", (0.044*s, 0.012*s, 0.008*s),
                         (0, (0.03 - 0.06 + i * 0.03)*s, 0.062*s), poly))
    # drum magazine: the silhouette signature of this weapon
    parts.append(cyl("drum", 0.098*s, 0.105*s, (0, -0.04*s, -0.100*s), poly, seg=10,
                     rot=(math.radians(90), 0, 0)))
    parts.append(cyl("drum_hub", 0.030*s, 0.115*s, (0, -0.04*s, -0.100*s), metal, seg=6,
                     rot=(math.radians(90), 0, 0)))
    # barrel shroud with cooling slots, then the muzzle
    parts.append(box("shroud", (0.060*s, 0.20*s, 0.070*s), (0, 0.30*s, 0.005*s), metal))
    for i in range(2):
        parts.append(box(f"slot_{i}", (0.066*s, 0.020*s, 0.030*s),
                         (0, (0.24 + i * 0.05)*s, 0.005*s), poly))
    parts.append(cyl("barrel", 0.014*s, 0.16*s, (0, 0.46*s, 0.005*s), metal, seg=6,
                     rot=(math.radians(90), 0, 0)))
    parts.append(cyl("muzzle", 0.024*s, 0.05*s, (0, 0.55*s, 0.005*s), metal, seg=6,
                     rot=(math.radians(90), 0, 0)))
    # pistol grip and trigger guard
    parts.append(box("grip", (0.038*s, 0.055*s, 0.115*s), (0, -0.09*s, -0.085*s), poly,
                     rot=(math.radians(12), 0, 0), taper=(0.85, 0.9)))
    parts.append(box("guard", (0.030*s, 0.075*s, 0.012*s), (0, -0.005*s, -0.075*s), metal))
    # stock
    parts.append(box("stock", (0.055*s, 0.13*s, 0.070*s), (0, -0.24*s, -0.010*s), poly,
                     taper=(0.9, 0.85)))
    parts.append(box("butt", (0.060*s, 0.020*s, 0.085*s), (0, -0.305*s, -0.010*s), metal))

    bpy.ops.object.select_all(action='DESELECT')
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    gun = bpy.context.view_layer.objects.active
    gun.name = "rifle_drum"
    tris = sum(len(p.vertices) - 2 for p in gun.data.polygons)
    dims = gun.dimensions
    print(f"[rifle] {tris} tris, dims {dims.x:.2f} x {dims.y:.2f} x {dims.z:.2f} m "
          f"(budget: reference gun median 190, max 432)")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.2f} MB)")


if __name__ == "__main__":
    main()
