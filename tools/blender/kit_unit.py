#!/usr/bin/env python3
"""kit_unit.py — assemble a DoW2-bar trooper from designed hard-surface parts.

Replaces the primitive blockout in parametric_unit_generator.py: every part here is
a flat-shaded, beveled, low-segment plate or tapered shell, placed so parts connect.
Target: ~3.5k tris, readable silhouette in 8 directions, at the reference budgets in
docs/UNIT_KIT_METHODOLOGY.md (armour <= 2500, head <= 1000, pack <= 300, rifle <= 200).

Usage:
  blender -b --python kit_unit.py -- --out /path/unit.blend [--height 1.9]
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector

FACTION = (0.42, 0.16, 0.12)   # rust-red primary
ACCENT = (0.72, 0.55, 0.22)    # brass
DARK = (0.10, 0.10, 0.11)
CLOTH = (0.22, 0.20, 0.17)


def mat(name, rgb, rough=0.65, metal=0.1):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def _finish(obj, m, bevel=0.006, segs=2):
    obj.data.materials.append(m)
    for p in obj.data.polygons:
        p.use_smooth = False
    if bevel > 0:
        b = obj.modifiers.new("bev", 'BEVEL')
        b.width = bevel
        b.segments = segs
        b.limit_method = 'ANGLE'
    return obj


def box(name, size, loc, m, taper=None, rot=(0, 0, 0), bevel=0.006):
    """Beveled box; `taper` scales the top face (0.6 = narrower at the top)."""
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    if taper:
        for v in bm.verts:
            if v.co.z > 0:
                v.co.x *= taper[0]; v.co.y *= taper[1]
    bm.to_mesh(me); bm.free()
    ob.location = loc
    ob.rotation_euler = rot
    return _finish(ob, m, bevel)


def cyl(name, r, h, loc, m, seg=10, rot=(0, 0, 0), bevel=0.004):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r, radius2=r, depth=h)
    bm.to_mesh(me); bm.free()
    ob.location = loc
    ob.rotation_euler = rot
    return _finish(ob, m, bevel)


def cone(name, r1, r2, h, loc, m, seg=8, rot=(0, 0, 0), bevel=0.004):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r1, radius2=r2, depth=h)
    bm.to_mesh(me); bm.free()
    ob.location = loc
    ob.rotation_euler = rot
    return _finish(ob, m, bevel)


def plate(name, w, d, h, loc, m, rot=(0, 0, 0), curve=0.0, taper=(1, 1), bevel=0.006):
    """A curved armour plate: boxed shell with a bowed front face."""
    ob = box(name, (w, d, h), loc, m, taper=taper, rot=rot, bevel=bevel)
    if curve:
        me = ob.data
        for v in me.vertices:
            if v.co.y < 0:
                v.co.z += curve * (1 - (v.co.x / (w / 2)) ** 2)
    return ob


def build(height=1.9):
    """Heights are contiguous: every part overlaps its neighbour, no gaps."""
    parts = []
    P = mat("kit_primary", FACTION, 0.55, 0.15)
    A = mat("kit_accent", ACCENT, 0.35, 0.8)
    D = mat("kit_dark", DARK, 0.7, 0.3)
    C = mat("kit_cloth", CLOTH, 0.9, 0.0)

    s = height / 1.9
    def z(v): return v * s

    # ---- legs: boot -> ankle -> greave -> knee -> thigh, each overlapping
    for side in (-1, 1):
        x = 0.145 * side * s
        parts.append(box(f"boot_{side}", (0.20*s, 0.32*s, 0.15*s), (x, -0.05*s, z(0.08)), D))
        parts.append(box(f"boot_toe_{side}", (0.19*s, 0.14*s, 0.11*s), (x, -0.19*s, z(0.06)), D, taper=(0.85, 0.85)))
        parts.append(box(f"ankle_{side}", (0.17*s, 0.18*s, 0.16*s), (x, -0.01*s, z(0.20)), D))
        parts.append(cone(f"greave_{side}", 0.135*s, 0.115*s, 0.30*s, (x, 0, z(0.38)), P, seg=8))
        parts.append(plate(f"shin_{side}", 0.17*s, 0.08*s, 0.26*s, (x, -0.085*s, z(0.42)), A, curve=0.02))
        parts.append(box(f"knee_{side}", (0.13*s, 0.12*s, 0.09*s), (x, -0.02*s, z(0.60)), A, taper=(0.9, 0.9)))
        parts.append(box(f"thigh_{side}", (0.18*s, 0.19*s, 0.30*s), (x, 0, z(0.78)), C, taper=(0.85, 0.85)))

    # ---- pelvis / belt / tabard
    parts.append(box("pelvis", (0.30*s, 0.25*s, 0.16*s), (0, 0, z(1.00)), C))
    parts.append(box("belt", (0.33*s, 0.23*s, 0.07*s), (0, 0, z(1.07)), D))
    parts.append(box("buckle", (0.10*s, 0.05*s, 0.06*s), (0, -0.12*s, z(1.07)), A))
    parts.append(box("tabard", (0.20*s, 0.03*s, 0.24*s), (0, -0.11*s, z(0.90)), C, taper=(0.8, 1.0)))

    # ---- torso: abdomen -> chest -> upper chest -> gorget (layered, overlapping)
    parts.append(box("abdomen", (0.27*s, 0.24*s, 0.16*s), (0, 0, z(1.16)), C, taper=(1.1, 1.1)))
    parts.append(plate("chest", 0.42*s, 0.33*s, 0.24*s, (0, 0.01*s, z(1.33)), P, curve=0.03, taper=(0.95, 0.95), rot=(math.radians(-6), 0, 0)))
    parts.append(plate("chest_upper", 0.44*s, 0.26*s, 0.15*s, (0, 0.03*s, z(1.47)), P, curve=0.03, taper=(0.9, 0.9), rot=(math.radians(-8), 0, 0)))
    parts.append(box("chest_relief", (0.16*s, 0.05*s, 0.10*s), (0, -0.13*s, z(1.36)), A))
    parts.append(box("gorget", (0.19*s, 0.18*s, 0.09*s), (0, 0, z(1.57)), A, taper=(0.8, 0.8)))

    # ---- shoulders: three overlapping curved plates seated on the torso
    for side in (-1, 1):
        x = 0.285 * side * s
        for i, (dz, w, d, tilt) in enumerate(((0.12, 0.30, 0.24, 30), (0.03, 0.33, 0.27, 22), (-0.07, 0.30, 0.24, 16))):
            parts.append(plate(f"pauldron_{side}_{i}", w*s, d*s, 0.055*s,
                               (x + 0.03*s*side, 0, z(1.47) + dz*s), P,
                               rot=(0, math.radians(tilt*side), 0), curve=0.035,
                               taper=(0.9, 0.9)))
        parts.append(box(f"pauldron_rim_{side}", (0.32*s, 0.26*s, 0.03*s),
                         (x + 0.03*s*side, 0, z(1.36)), A,
                         rot=(0, math.radians(14*side), 0)))
        for k, (sx, sz) in enumerate(((0.10, 0.02), (0.05, -0.06))):
            parts.append(cone(f"spike_{side}_{k}", 0.035*s, 0.005*s, 0.10*s,
                              (x + sx*s*side, 0, z(1.58) + sz*s), A, seg=6,
                              rot=(0, math.radians(70*side), 0)))

    # ---- arms: upper -> elbow -> forearm -> hand, all visible in front view
    for side in (-1, 1):
        x = 0.275 * side * s
        parts.append(cone(f"upper_arm_{side}", 0.075*s, 0.065*s, 0.24*s, (x, 0, z(1.30)), C, seg=8))
        parts.append(box(f"elbow_{side}", (0.11*s, 0.11*s, 0.07*s), (x, 0, z(1.17)), A))
        parts.append(cone(f"forearm_{side}", 0.07*s, 0.08*s, 0.22*s, (x, -0.02*s, z(1.04)), P, seg=8))
        parts.append(box(f"hand_{side}", (0.075*s, 0.10*s, 0.09*s), (x, -0.03*s, z(0.92)), D))

    # ---- rifle: gripped by the right hand, supported by the left
    rx = 0.275 * s
    parts.append(box("rifle_receiver", (0.07*s, 0.30*s, 0.08*s), (rx, -0.14*s, z(0.94)), D))
    parts.append(cyl("rifle_barrel", 0.022*s, 0.30*s, (rx, -0.36*s, z(0.95)), D, seg=8,
                     rot=(math.radians(90), 0, 0)))
    parts.append(box("rifle_mag", (0.05*s, 0.06*s, 0.13*s), (rx, -0.04*s, z(0.86)), A, taper=(0.9, 0.9)))
    parts.append(box("rifle_stock", (0.06*s, 0.12*s, 0.07*s), (rx, 0.06*s, z(0.95)), C))
    parts.append(box("rifle_grip", (0.04*s, 0.05*s, 0.08*s), (rx, -0.02*s, z(0.90)), D))
    parts.append(box("rifle_scope", (0.04*s, 0.10*s, 0.04*s), (rx, -0.16*s, z(1.00)), A))

    # ---- helmet: tapered shell + brow + visor + rebreather + crest
    parts.append(cone("helmet_shell", 0.125*s, 0.105*s, 0.17*s, (0, 0, z(1.75)), P, seg=10))
    parts.append(box("helmet_brow", (0.22*s, 0.06*s, 0.05*s), (0, -0.09*s, z(1.78)), A))
    parts.append(box("visor", (0.16*s, 0.05*s, 0.05*s), (0, -0.11*s, z(1.72)), D))
    parts.append(box("rebreather", (0.11*s, 0.07*s, 0.06*s), (0, -0.11*s, z(1.67)), D, taper=(0.85, 0.85)))
    parts.append(box("crest", (0.035*s, 0.15*s, 0.07*s), (0, 0.01*s, z(1.86)), A))
    parts.append(box("neck", (0.11*s, 0.11*s, 0.06*s), (0, 0, z(1.64)), C))

    # ---- robe: six tapered panels hanging from the belt (silhouette mass)
    for i in range(6):
        ang = math.radians(-75 + 30 * i)
        px = math.sin(ang) * 0.20 * s
        py = -math.cos(ang) * 0.16 * s
        parts.append(box(f"robe_{i}", (0.10*s, 0.02*s, 0.34*s),
                         (px, py, z(0.80)), C,
                         rot=(0, 0, ang), taper=(1.0, 1.0), bevel=0.003))

    # ---- backpack with vents and a canister
    parts.append(box("pack", (0.30*s, 0.13*s, 0.30*s), (0, 0.18*s, z(1.40)), P, taper=(0.9, 0.95)))
    for i, dz in enumerate((0.09, 0.0)):
        parts.append(box(f"vent_{i}", (0.22*s, 0.04*s, 0.05*s), (0, 0.25*s, z(1.40) + dz*s), D))
    parts.append(cyl("canister", 0.045*s, 0.22*s, (0.10*s, 0.26*s, z(1.40)), A, seg=8))

    return parts


def join(parts, name="kit_unit"):
    bpy.ops.object.select_all(action='DESELECT')
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    return ob


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = "/tmp/kit_unit.blend"
    height = 1.9
    for i, a in enumerate(argv):
        if a == "--out": out = argv[i + 1]
        if a == "--height": height = float(argv[i + 1])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts = build(height)
    ob = join(parts)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    print(f"KIT parts={len(parts)} tris~{tris} verts={len(ob.data.vertices)}")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("SAVED", out)


if __name__ == "__main__":
    main()
