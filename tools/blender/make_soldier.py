#!/usr/bin/env python3
"""make_soldier.py — build a weaponless IoA soldier from the concept sheet.

Reviewed from output/img23d/line_infantry_mv/front.png (561x1162 px, aspect 0.48):
helmet and plate carrier are dark blue-grey (60,64,74), trousers light grey camo
(150,150,146), boots mid blue-grey (80,87,98); shoulder line at 20 % of height, waist
50 %, knees 75 %.

Built from scratch, in an A-pose, with NO weapon: a weapon is a separate part attached
at hand_R afterwards. Budget: unit median 3,687 tris (reference), armour <= 2,500.

Usage:
  blender -b --python make_soldier.py -- --out out/soldier.glb [--height 1.85]
"""
import bpy, bmesh, math, os, sys


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"out": "/tmp/soldier.glb", "height": 1.85}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["height"] = float(a["height"])
    return a


def mat(name, rgb, metal=0.0, rough=0.7):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (rgb[0]/255, rgb[1]/255, rgb[2]/255, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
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


def cyl(name, r1, r2, depth, loc, m, seg=8, rot=(0, 0, 0)):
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


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    H = a["height"]; s = H / 1.85

    # colours sampled from the concept sheet
    ARMOUR = mat("armour", (60, 64, 74), 0.15, 0.55)      # helmet, plate carrier
    CLOTH = mat("cloth", (150, 150, 146), 0.0, 0.85)      # camo trousers
    BOOT = mat("boot", (80, 87, 98), 0.0, 0.75)
    GLOVE = mat("glove", (45, 48, 55), 0.0, 0.8)
    WEBBING = mat("webbing", (52, 56, 64), 0.0, 0.8)

    parts = []
    def z(v): return v * s
    # proportions from the measured sheet: shoulders 0.80 H, waist 0.50 H, knees 0.25 H
    SHOULDER, WAIST, KNEE = 0.80 * H, 0.50 * H, 0.25 * H

    # ---- legs: hip -> knee -> ankle -> boot, stacked so the parts connect
    for side in (-1, 1):
        x = 0.105 * s * side
        thigh_h = WAIST - KNEE
        parts.append(box(f"thigh_{side}", (0.165*s, 0.175*s, thigh_h),
                         (x, 0, (WAIST + KNEE) / 2), CLOTH, taper=(0.82, 0.85)))
        parts.append(box(f"kneepad_{side}", (0.16*s, 0.08*s, 0.10*s),
                         (x, -0.075*s, KNEE), ARMOUR, taper=(0.9, 0.9)))
        shin_h = KNEE - 0.13*s
        parts.append(box(f"shin_{side}", (0.15*s, 0.16*s, shin_h),
                         (x, 0, KNEE - shin_h/2), CLOTH, taper=(1.12, 1.1)))
        parts.append(box(f"boot_{side}", (0.17*s, 0.27*s, 0.13*s), (x, -0.045*s, 0.065*s), BOOT))
        parts.append(box(f"boot_toe_{side}", (0.16*s, 0.10*s, 0.08*s),
                         (x, -0.175*s, 0.04*s), BOOT, taper=(0.85, 0.9)))

    # ---- pelvis, belt, pouches
    parts.append(box("pelvis", (0.31*s, 0.21*s, 0.16*s), (0, 0, WAIST + 0.06*s), CLOTH))
    parts.append(box("belt", (0.335*s, 0.225*s, 0.07*s), (0, 0, WAIST + 0.15*s), WEBBING))
    for i, dx in enumerate((-0.10, 0.0, 0.10)):
        parts.append(box(f"belt_pouch_{i}", (0.075*s, 0.06*s, 0.11*s),
                         (dx*s, -0.13*s, WAIST + 0.07*s), WEBBING))

    # ---- torso: plate carrier front and back, shoulder straps, chest pouches
    chest_z = WAIST + 0.19*s
    parts.append(box("carrier_front", (0.36*s, 0.115*s, 0.42*s),
                     (0, -0.085*s, chest_z + 0.19*s), ARMOUR, taper=(0.95, 0.95)))
    parts.append(box("carrier_back", (0.34*s, 0.10*s, 0.40*s),
                     (0, 0.10*s, chest_z + 0.19*s), ARMOUR, taper=(0.95, 0.95)))
    for side in (-1, 1):
        parts.append(box(f"strap_{side}", (0.075*s, 0.24*s, 0.05*s),
                         (0.115*s*side, 0.0, SHOULDER - 0.02*s), WEBBING))
    for i, dz in enumerate((0.30, 0.20)):
        parts.append(box(f"chest_pouch_{i}", (0.16*s, 0.055*s, 0.09*s),
                         (0, -0.15*s, chest_z + dz*s), WEBBING))
    parts.append(box("collar", (0.20*s, 0.16*s, 0.07*s), (0, 0, SHOULDER + 0.01*s), ARMOUR,
                     taper=(0.8, 0.85)))

    # ---- arms in A-pose: stacked from the shoulder down, hands open for a weapon
    for side in (-1, 1):
        sx = 0.150 * s * side
        tilt = math.radians(12 * side)
        parts.append(cyl(f"upperarm_{side}", 0.070*s, 0.058*s, 0.26*s,
                         (sx + 0.02*s*side, 0, SHOULDER - 0.13*s), CLOTH, seg=8,
                         rot=(0, tilt, 0)))
        parts.append(box(f"elbowpad_{side}", (0.10*s, 0.10*s, 0.07*s),
                         (sx + 0.05*s*side, 0, SHOULDER - 0.26*s), ARMOUR))
        parts.append(cyl(f"forearm_{side}", 0.056*s, 0.05*s, 0.24*s,
                         (sx + 0.08*s*side, -0.01*s, SHOULDER - 0.39*s), CLOTH, seg=8,
                         rot=(0, tilt, 0)))
        parts.append(box(f"glove_{side}", (0.085*s, 0.10*s, 0.10*s),
                         (sx + 0.11*s*side, -0.02*s, SHOULDER - 0.52*s), GLOVE,
                         rot=(0, tilt, 0)))

    # ---- head: helmet shell, visor, NVG mount, side rails, chin strap
    head_z = SHOULDER + 0.075*s
    parts.append(cyl("helmet", 0.125*s, 0.105*s, 0.19*s, (0, 0, head_z + 0.075*s), ARMOUR, seg=10))
    parts.append(box("visor", (0.175*s, 0.055*s, 0.075*s), (0, -0.105*s, head_z + 0.045*s), GLOVE))
    parts.append(box("nvg_mount", (0.055*s, 0.05*s, 0.045*s), (0, -0.125*s, head_z + 0.115*s), WEBBING))
    for side in (-1, 1):
        parts.append(box(f"rail_{side}", (0.022*s, 0.10*s, 0.035*s),
                         (0.115*s*side, 0, head_z + 0.06*s), WEBBING))
    parts.append(box("jaw", (0.145*s, 0.15*s, 0.06*s), (0, -0.01*s, head_z - 0.01*s), ARMOUR,
                     taper=(0.9, 0.9)))

    # ---- backpack
    parts.append(box("pack", (0.30*s, 0.14*s, 0.34*s), (0, 0.19*s, chest_z + 0.20*s), WEBBING,
                     taper=(0.92, 0.95)))
    parts.append(cyl("pack_roll", 0.055*s, 0.055*s, 0.28*s, (0, 0.20*s, SHOULDER - 0.02*s),
                     CLOTH, seg=8, rot=(0, math.radians(90), 0)))

    bpy.ops.object.select_all(action='DESELECT')
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = "soldier_body"
    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    print(f"[soldier] {len(parts)} parts, {tris} tris, height {body.dimensions.z:.2f} m "
          f"(reference unit median 3,687)")
    print(f"[soldier] materials: {[m.name for m in body.data.materials]}")
    print("[soldier] weaponless, A-pose — a weapon attaches at hand_R afterwards")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.2f} MB)")


if __name__ == "__main__":
    main()
