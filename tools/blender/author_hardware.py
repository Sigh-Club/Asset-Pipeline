#!/usr/bin/env python3
"""author_hardware.py — the two pieces the reconstruction cannot supply.

A model confirmed what the measurements implied: baking transfers smoothness, not design. The
cuirass has no plate breaks and the rifle is a merged blob because the reconstruction never
contained either. Both have to be authored as geometry.

Built here:
  * cuirass as four overlapping plates — upper chest, lower chest, two abdomen segments — with
    real rims, so there are panel breaks to read at silhouette and at grazing angles
  * a rifle as a hard-surface assembly: receiver, barrel, suppressor, magazine, stock, optic

They are placed over the existing rig and join the same skeleton.

  blender -b --python author_hardware.py -- --unit unit.glb --rig rig.glb --out unit_hw.glb
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu
import formlib as F

FORGE = (0.188, 0.282, 0.376)
DEEP = (0.282, 0.376, 0.471)
GOLD = (0.831, 0.686, 0.216)
GUN = (0.149, 0.161, 0.180)
VISOR = (0.520, 0.820, 0.900)


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "rig": None, "out": "/tmp/unit_hw.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def mat(name, rgb, rough=0.55):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0 if rgb != GUN else 0.6
    return m


def plate(name, w, d, h, z0, rgb, taper=0.94, n=2.5):
    """One armour plate: a curved superellipse shell with a real rim.

    n=3.2 made a flat box; 2.5 gives the squared-off-but-curved section plate armour has, and
    the front offset bows the plate outward so it is not a slab.
    """
    bm = bmesh.new()
    stations = []
    for i in range(5):
        t = i / 4.0
        k = 1.0 - (1.0 - taper) * t
        bulge = 0.018 * (1.0 - abs(t - 0.5) * 2.0)
        stations.append({"z": t * h, "a": (w * 0.5) * k, "b": (d * 0.5) * k, "n": n,
                         "front": bulge})
    F.loft(bm, stations, 18)
    F.bevel_silhouette(bm, 0.005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat(f"m_{name}", rgb))
    bpy.context.view_layer.objects.active = ob
    so = ob.modifiers.new("s", 'SOLIDIFY')
    so.thickness = 0.014
    so.offset = 1.0
    so.use_rim = True
    bpy.ops.object.modifier_apply(modifier=so.name)
    ob.location.z = z0
    return ob


def box(name, sx, sy, sz, loc, rgb, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    bv = ob.modifiers.new("b", 'BEVEL')
    bv.width = 0.006
    bv.segments = 1
    bpy.ops.object.modifier_apply(modifier=bv.name)
    ob.data.materials.append(mat(f"m_{name}", rgb))
    return ob


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    bj = cu.bind_joints(a["unit"]) or cu.bind_joints(a["rig"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    H = hi.z - lo.z
    cx = (lo.x + hi.x) * 0.5
    cy = (lo.y + hi.y) * 0.5
    print(f"[hw] body {H:.2f} m, centre {cx:.2f},{cy:.2f}, floor {lo.z:.2f}")

    # ---- measure the chest from the mesh, not from fractions of a body we did not measure ----
    # the unit is 2.01 m and its height distribution is not the sheet's, so height fractions
    # put the plates at the jaw. Take the torso's own cross-section instead.
    allv = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    # 0.22H caught the arms, which made the "torso" 0.87 m wide and the plates a flat box.
    # 0.13H is the chest alone.
    torso = [p for p in allv if 0.54 <= (p.z - lo.z) / H <= 0.78 and abs(p.x - cx) < 0.13 * H]
    if torso:
        tlo = Vector((min(p.x for p in torso), min(p.y for p in torso), min(p.z for p in torso)))
        thi = Vector((max(p.x for p in torso), max(p.y for p in torso), max(p.z for p in torso)))
        cw = (thi.x - tlo.x)
        cd = (thi.y - tlo.y)
        cz = tlo.z
        ch = thi.z - tlo.z
        print(f"[hw] measured torso {cw:.2f}x{cd:.2f}x{ch:.2f} at z {cz:.2f}")
    else:
        cw, cd, ch, cz = 0.40, 0.30, 0.45, lo.z + 0.55 * H

    made = []
    spec = [
        ("chest_upper", cw * 0.98, cd * 0.92, ch * 0.36, cz + ch * 0.62, FORGE),
        ("chest_lower", cw * 0.92, cd * 0.88, ch * 0.30, cz + ch * 0.34, FORGE),
        ("abdomen_1",   cw * 0.80, cd * 0.80, ch * 0.20, cz + ch * 0.16, DEEP),
        ("abdomen_2",   cw * 0.74, cd * 0.74, ch * 0.16, cz + ch * 0.02, DEEP),
    ]
    for nm, w, d, h, z0, rgb in spec:
        ob = plate(nm, w, d, h, z0, rgb)
        ob.location.x = cx
        ob.location.y = (tlo.y + thi.y) * 0.5
        made.append(ob)
    trim = plate("chest_trim", cw * 1.00, cd * 0.94, 0.024, cz + ch * 0.94, GOLD, taper=1.0)
    trim.location.x = cx
    trim.location.y = (tlo.y + thi.y) * 0.5
    made.append(trim)

    # ---- rifle: hard-surface assembly, not a blob ----
    # the rifle sits where the hands actually are: the most forward geometry at chest height
    fwd = [p for p in allv if abs((p.z - lo.z) / H - 0.62) < 0.12]
    hand = min(fwd, key=lambda p: p.y) if fwd else Vector((cx - 0.15, cy - 0.25, lo.z + 0.55 * H))
    # the most-forward point is one hand; the rifle belongs between them, on the centreline
    hands = [p for p in fwd if p.y < hand.y + 0.06]
    hx = cx
    hz = sum(p.z for p in hands) / max(len(hands), 1)
    hy = min(p.y for p in hands) if hands else hand.y
    print(f"[hw] rifle anchor {hx:.2f},{hy:.2f},{hz:.2f} (centred between hands)")
    rz = hz
    ry = hy + 0.12
    parts = [
        box("rifle_receiver", 0.075, 0.34, 0.085, (hx, ry, rz), GUN),
        box("rifle_barrel",   0.032, 0.30, 0.032, (hx, ry - 0.30, rz + 0.01), GUN),
        box("rifle_suppressor", 0.048, 0.16, 0.048, (hx, ry - 0.50, rz + 0.01), GUN),
        box("rifle_mag",      0.055, 0.09, 0.17, (hx, ry - 0.02, rz - 0.11), GUN),
        box("rifle_stock",    0.055, 0.22, 0.10, (hx, ry + 0.27, rz - 0.01), DEEP),
        box("rifle_optic",    0.042, 0.10, 0.05, (hx, ry - 0.10, rz + 0.07), GUN),
        box("rifle_grip",     0.045, 0.06, 0.11, (hx, ry + 0.09, rz - 0.09), GUN),
    ]
    made += parts

    # ---- the remaining elements: helm, pauldrons, thigh and shin plates, boots ----
    # Every named element on the sheet is a separate hard-surface piece. Leaving any of them
    # to the smooth sculpt is what makes the result read as a mannequin.
    def region(zf0, zf1, halfw):
        sel = [p for p in allv
               if zf0 <= (p.z - lo.z) / H <= zf1 and abs(p.x - cx) < halfw * H]
        if not sel:
            return None
        a = Vector((min(p.x for p in sel), min(p.y for p in sel), min(p.z for p in sel)))
        b = Vector((max(p.x for p in sel), max(p.y for p in sel), max(p.z for p in sel)))
        return a, b

    # helm: encloses the head, with a brow band and a visor slot
    hr = region(0.86, 1.00, 0.10)
    if hr:
        rlo, rhi = hr
        hh = (rhi.z - rlo.z) * 1.18
        helm = plate("helm_shell", (rhi.x - rlo.x) * 1.55, (rhi.y - rlo.y) * 1.45, hh * 1.15,
                     rlo.z - 0.02, FORGE, taper=0.72, n=2.4)
        helm.location.x = (rlo.x + rhi.x) * 0.5
        helm.location.y = (rlo.y + rhi.y) * 0.5
        made.append(helm)
        brow = plate("helm_brow", (rhi.x - rlo.x) * 1.60, (rhi.y - rlo.y) * 0.70, 0.034,
                     rlo.z + hh * 0.60, DEEP, taper=1.0, n=2.6)
        brow.location.x = (rlo.x + rhi.x) * 0.5
        brow.location.y = rlo.y + (rhi.y - rlo.y) * 0.18
        made.append(brow)
        visor = box("helm_visor", (rhi.x - rlo.x) * 0.72, 0.020, 0.034,
                    ((rlo.x + rhi.x) * 0.5, rlo.y + (rhi.y - rlo.y) * 0.16, rlo.z + hh * 0.60), VISOR)
        made.append(visor)

    # pauldrons: one per shoulder, wide and overlapping the upper arm
    for side, sx in (("L", 1.0), ("R", -1.0)):
        pr = region(0.72, 0.84, 0.30)
        if pr:
            rlo, rhi = pr
            half = 0.5 * (rhi.x - rlo.x)
            pw = half * 0.92
            p = plate(f"pauldron_{side}", pw, (rhi.y - rlo.y) * 0.92, 0.20,
                      rlo.z + (rhi.z - rlo.z) * 0.15, FORGE, taper=0.80, n=2.4)
            p.location.x = cx + sx * half * 0.80
            p.location.y = (rlo.y + rhi.y) * 0.5
            made.append(p)

    # thigh and shin plates, per leg
    for side, sx in (("L", 1.0), ("R", -1.0)):
        for nm, z0, z1, hgt, rgb in ((f"thigh_plate_{side}", 0.30, 0.46, 0.26, DEEP),
                                     (f"shin_plate_{side}", 0.10, 0.26, 0.22, DEEP)):
            r = region(z0, z1, 0.20)
            if not r:
                continue
            rlo, rhi = r
            half = 0.5 * (rhi.x - rlo.x)
            pl = plate(nm, half * 0.78, (rhi.y - rlo.y) * 0.92, hgt * 1.15,
                       rlo.z + (rhi.z - rlo.z) * 0.10, rgb, taper=0.86, n=2.6)
            pl.location.x = cx + sx * half * 0.48
            pl.location.y = (rlo.y + rhi.y) * 0.5
            made.append(pl)

    # boots
    for side, sx in (("L", 1.0), ("R", -1.0)):
        r = region(0.00, 0.06, 0.20)
        if not r:
            continue
        rlo, rhi = r
        half = 0.5 * (rhi.x - rlo.x)
        bt = plate(f"boot_{side}", half * 0.80, (rhi.y - rlo.y) * 1.15, (rhi.z - rlo.z) * 1.25,
                   rlo.z, GUN, taper=0.92, n=3.0)
        bt.location.x = cx + sx * half * 0.48
        bt.location.y = (rlo.y + rhi.y) * 0.5
        made.append(bt)

    tris = 0
    for ob in made:
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
        m = ob.modifiers.new("Armature", 'ARMATURE')
        m.object = arm
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        # rigid bind to the chest for armour, the weapon socket for the rifle
        bone = "chest" if "chest" in ob.name or "abdomen" in ob.name else cu.resolve("weapon_R")
        for vg in list(ob.vertex_groups):
            ob.vertex_groups.remove(vg)
        vg = ob.vertex_groups.new(name=bone)
        vg.add(range(len(ob.data.vertices)), 1.0, 'REPLACE')
    print(f"[hw] {len(made)} authored pieces, {tris} tris")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
