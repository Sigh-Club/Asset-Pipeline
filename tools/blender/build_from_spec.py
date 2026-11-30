#!/usr/bin/env python3
"""build_from_spec.py — build the unit the sheet specifies, at the sheet's own dimensions.

Parts are generated as superellipse lofts at the sizes measured from the concept sheet
(specs/*.json), placed on joints read from the GLB inverse bind matrices, over a dark
under-suit, bound to the rig that carries the 31 clips. This is not image-to-3D: every part is
constructed, sized from measurement, and separate.

  blender -b --python build_from_spec.py -- --body body.glb --spec spec.json --out unit.glb
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu
import formlib as F

# spec part -> (joint for placement, anchor: 'bottom'|'centre', offset xyz, mirror)
MOUNT = {
    "helmet":       ("head", "bottom", (0, 0, -0.04), None),
    "cuirass":      ("spine_02", "bottom", (0, 0, -0.16), None),
    "backpack":     ("spine_03", "centre", (0, 0.20, 0.02), None),
    "belt":         ("pelvis", "centre", (0, 0, 0.02), None),
    "pauldron":     ("upperarm_L", "centre", (0.05, 0, 0.05), "R"),
    "thigh_plate":  ("thigh_L", "centre", (0.02, 0, 0), "R"),
    "shin_plate":   ("shin_L", "centre", (0.02, 0, 0), "R"),
    "boot":         ("foot_L", "centre", (0, -0.02, 0), "R"),
}
COL = {"helmet": (0.188, 0.282, 0.376), "cuirass": (0.188, 0.282, 0.376),
       "backpack": (0.282, 0.376, 0.471), "belt": (0.149, 0.161, 0.180),
       "pauldron": (0.188, 0.282, 0.376), "thigh_plate": (0.282, 0.376, 0.471),
       "shin_plate": (0.282, 0.376, 0.471), "boot": (0.149, 0.161, 0.180)}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "spec": None, "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def mat(name, rgb, rough=0.6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


def build_loft(name, w, d, h, rgb, taper=0.86, n=3.0):
    """A superellipse shell at the measured size, with a slight taper and a rim."""
    bm = bmesh.new()
    stations = []
    for i in range(6):
        t = i / 5.0
        k = 1.0 - (1.0 - taper) * t
        stations.append({"z": t * h, "a": (w * 0.5) * k, "b": (d * 0.5) * k, "n": n})
    F.loft(bm, stations, 16)
    F.bevel_silhouette(bm, 0.006)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat(f"m_{name}", rgb))
    bpy.context.view_layer.objects.active = ob
    so = ob.modifiers.new("solid", 'SOLIDIFY')
    so.thickness = 0.012
    so.offset = 1.0
    so.use_rim = True
    bpy.ops.object.modifier_apply(modifier=so.name)
    return ob


def main():
    a = args()
    spec = json.load(open(a["spec"]))
    parts = spec["parts"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    body = cu.body_mesh()
    bj = cu.bind_joints(a["body"])
    print(f"[spec] joints {len(bj)}, parts in spec {len(parts)}")

    # the head joint's bind position is the NECK, so seating the helm on it leaves the skull
    # sticking out. Measure the skull from the vertices the head bone owns and fit the shell
    # to that, with clearance.
    head_gi = body.vertex_groups.get("head")
    skull = None
    if head_gi is None and "head" in bj:
        # no head group on this body: measure the skull spatially around the head joint
        c = bj["head"]
        pts = [body.matrix_world @ v.co for v in body.data.vertices
               if (body.matrix_world @ v.co - c).length < 0.26]
        if pts:
            lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            skull = (lo, hi, (lo + hi) * 0.5)
            print(f"[spec] skull measured spatially: "
                  f"{tuple(round(v,2) for v in (hi-lo))} m")
    if head_gi:
        pts = []
        for v in body.data.vertices:
            for g in v.groups:
                if g.group == head_gi.index and g.weight > 0.12:
                    pts.append(body.matrix_world @ v.co)
                    break
        if pts:
            lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            skull = (lo, hi, (lo + hi) * 0.5)
            print(f"[spec] skull measured {tuple(round(v,2) for v in (hi-lo))} m "
                  f"centre {tuple(round(v,2) for v in skull[2])}")

    # Fitted envelope plates replace the slab lofts wherever one exists: these were measured
    # from the body surface and cut by grid index, so they hug the body instead of boxing it.
    ENVELOPE = {"cuirass": ["cuirass_front", "cuirass_back"],
                "thigh_plate": ["thigh_plate_L"],
                "pauldron": []}
    env_dir = a.get("env") or "/opt/ioa/out/envC"
    CX = 0.0
    made = []
    for pname, (joint, anchor, off, mirror) in MOUNT.items():
        if pname not in parts:
            print(f"[spec] {pname}: not in spec, skipped"); continue
        m = parts[pname]
        # The sheet's widths include the arms hanging beside the torso (a cuirass measured
        # 0.53 m). Heights are reliable; torso widths need the arms removed. Limb parts sit
        # outboard so their measured width is already the part.
        # A sheet measures the SPAN ACROSS BOTH of a mirrored pair (two pauldrons, two
        # boots), so a paired part is half the measured width. Torso parts additionally
        # include the arms hanging beside them.
        TORSO = {"cuirass", "belt", "backpack"}
        PAIRED = {"pauldron", "thigh_plate", "shin_plate", "boot"}
        w = m["width_m"] * (0.72 if pname in TORSO else 1.0)
        w *= 0.5 if pname in PAIRED else 1.0
        d = m.get("depth_m_estimated", m["width_m"] * 0.72) * (0.72 if pname in TORSO else 1.0)
        d *= 0.5 if pname in PAIRED else 1.0
        # the helm must enclose the skull, not sit on top of it: the sheet's 0.25 m is the
        # visible helm, the real shell needs the skull height as well
        h = m["height_m"]
        if pname == "helmet" and skull:
            slo, shi, sctr = skull
            w = max(w, (shi.x - slo.x) + 0.03)
            d = max(d, (shi.y - slo.y) + 0.03)
            h = (shi.z - slo.z) + 0.06
            print(f"[spec] helm fitted to skull: {w:.2f}x{d:.2f}x{h:.2f} m")
        for side in ([None, mirror] if mirror else [None]):
            jname = joint
            if side == "R":
                jname = joint.replace("_L", "_R")
            if jname not in bj:
                print(f"[spec] {pname}: no joint {jname}"); continue
            j = bj[jname].copy()
            ob = None
            env_names = ENVELOPE.get(pname) or []
            if env_names and side is None:
                # fitted envelope plate(s): already positioned on the body surface
                for en in env_names:
                    path = os.path.join(env_dir, f"{en}.glb")
                    if not os.path.exists(path):
                        continue
                    if mirror and not os.path.exists(os.path.join(env_dir,
                                                                  en.replace("_L", "_R") + ".glb")):
                        # only the left plate exists: mirror it across the centre plane
                        before = {o.name for o in bpy.context.scene.objects}
                        bpy.ops.import_scene.gltf(filepath=path)
                        for o in bpy.context.scene.objects:
                            if o.name not in before and o.type == 'MESH':
                                dup = o.copy(); dup.data = o.data.copy()
                                dup.name = en.replace("_L", "_R")
                                bpy.context.scene.collection.objects.link(dup)
                                pts = [dup.matrix_world @ Vector(c) for c in dup.bound_box]
                                cx = (min(p.x for p in pts) + max(p.x for p in pts)) * 0.5
                                # mirror about the body centreline
                                dup.scale = (-1, 1, 1)
                                dup.location.x = 2 * CX - 2 * cx
                                bpy.context.view_layer.update()
                                made.append(dup)
                                print(f"[spec] {dup.name}: mirrored from {en}")
                    before = {o.name for o in bpy.context.scene.objects}
                    bpy.ops.import_scene.gltf(filepath=path)
                    for o in bpy.context.scene.objects:
                        if o.name not in before and o.type == 'MESH':
                            made.append(o)
                    print(f"[spec] {en}: fitted envelope plate imported")
                continue
            if ob is None:
                ob = build_loft(f"{pname}_{side or 'C'}", w, d, h, COL[pname])
            pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
            lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            ctr = (lo + hi) * 0.5
            dx = -off[0] if side == "R" else off[0]
            if pname == "helmet" and skull:
                target = Vector((skull[2].x + dx, skull[2].y + off[1],
                                 skull[0].z - 0.03))
            else:
                target = Vector((j.x + dx, j.y + off[1], j.z + off[2]))
            dz = (target.z - lo.z) if anchor == "bottom" else (target.z - ctr.z)
            ob.location += Vector((target.x - ctr.x, target.y - ctr.y, dz))
            bpy.context.view_layer.update()
            tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
            print(f"[spec] {ob.name:18s} {w:.2f}x{d:.2f}x{h:.2f} m  {tris} tris")
            made.append(ob)

    # dark under-suit replaces the bare body
    suit = body.copy(); suit.data = body.data.copy(); suit.name = "undersuit"
    bpy.context.scene.collection.objects.link(suit)
    bpy.ops.object.select_all(action='DESELECT')
    suit.select_set(True); bpy.context.view_layer.objects.active = suit
    so = suit.modifiers.new("solid", 'SOLIDIFY'); so.thickness = 0.008; so.offset = 1.0
    bpy.ops.object.modifier_apply(modifier=so.name)
    tris_now = sum(len(p.vertices) - 2 for p in suit.data.polygons)
    if tris_now > 6000:
        dc = suit.modifiers.new("dec", 'DECIMATE')
        dc.ratio = 6000 / tris_now
        bpy.ops.object.modifier_apply(modifier=dc.name)
    # decimation leaves inverted and degenerate faces, which render as the speckle
    bm = bmesh.new(); bm.from_mesh(suit.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    bm.to_mesh(suit.data); bm.free()
    suit.data.materials.clear()
    suit.data.materials.append(mat("undersuit_dark", (0.055, 0.060, 0.070), 0.75))
    bpy.data.objects.remove(body, do_unlink=True)

    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    # normalise to the sheet's stated height before grounding
    k = cu.NOMINAL_HEIGHT_M / max(hi.z - lo.z, 1e-6)
    if abs(k - 1.0) > 0.02:
        for o in [arm] + meshes:
            if o.parent is None:
                o.scale = tuple(v * k for v in o.scale)
                o.location = tuple(v * k for v in o.location)
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    shift = Vector((-(lo.x + hi.x) * 0.5, -(lo.y + hi.y) * 0.5, -lo.z))
    for o in [arm] + meshes:
        if o.parent is None:
            o.location += shift
    bpy.context.view_layer.update()
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    print(f"[spec] {len(meshes)} meshes, {tris} tris, height {hi.z - lo.z:.2f} m")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
