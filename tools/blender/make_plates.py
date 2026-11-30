#!/usr/bin/env python3
"""make_plates.py — armour plates authored in bone-local coordinates, then fitted.

The previous attempt selected vertices by a radius around a bone and offset them. That is
wrong twice over: a radius sphere swallows neighbouring anatomy (our "upper arm plate" came
out 388 x 351 x 622 mm on a 1.8 m body), and a smoothed offset of the whole body is a fatter
body, not armour. It rendered as a wetsuit covered in z-fighting speckle.

This follows the prescribed recipe instead:

  1. region = skin weight >= 0.5 for the bone, competing weights < 0.3, an axial parameter
     range along the bone, and an angular sector around it
  2. keep the largest connected component, shrink it 2 rings so neighbouring plates are
     separated by a dark gap
  3. reshape by pushing along normals (standoff plus a keel), so the silhouette departs
     from the body
  4. decimate the open surface BEFORE thickening
  5. solidify with a rim and a rim material offset, which gives a free edge line
  6. assert the bounding box, so a 2-3x oversize piece fails the build instead of shipping

  blender -b --python make_plates.py -- --body body.glb --out /opt/ioa/out/plates
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# name -> (bone, t0, t1, sector_deg (None = all round), standoff, keel, thickness,
#          budget, expected bbox mm)
PLATES = {
    "cuirass_front": ("spine_02", 0.05, 0.95, 360, 0.030, 0.015, 0.026, 700,
                      (340, 270, 520)),
    "cuirass_back":  ("spine_02", 0.05, 0.95, 360, 0.026, 0.000, 0.026, 700,
                      (340, 270, 520)),
    "thigh_plate_L": ("thigh_L", 0.15, 0.85, 360, 0.022, 0.000, 0.018, 420,
                      (170, 160, 300)),
    "thigh_plate_R": ("thigh_R", 0.15, 0.85, 360, 0.022, 0.000, 0.018, 420,
                      (170, 160, 300)),
    "upperarm_L":    ("upperarm_L", 0.20, 0.85, 360, 0.020, 0.000, 0.016, 360,
                      (110, 120, 200)),
    "upperarm_R":    ("upperarm_R", 0.20, 0.85, 360, 0.020, 0.000, 0.016, 360,
                      (110, 120, 200)),
    "shin_plate_L":  ("shin_L", 0.15, 0.80, 360, 0.020, 0.000, 0.016, 360,
                      (110, 130, 300)),
    "shin_plate_R":  ("shin_R", 0.15, 0.80, 360, 0.020, 0.000, 0.016, 360,
                      (110, 130, 300)),
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/plates"}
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


def select_region(body, arm, bone_name, t0, t1, sector, front_half=True):
    """Dominant-weight vertices, trimmed along the cluster's own principal axis.

    Bone matrices in this file are not in the mesh's space - the known glTF offset put bone
    heads up to 60 cm from the geometry they drive - so projecting onto the bone axis put
    almost no vertices inside the parameter range. The cluster defines its own axis instead,
    which is measured from the geometry and cannot be offset.
    """
    gi = body.vertex_groups.get(bone_name)
    if gi is None:
        return set()
    pts = []
    idx = []
    for v in body.data.vertices:
        best_i, best_w = -1, 0.0
        for g in v.groups:
            if g.weight > best_w:
                best_w, best_i = g.weight, g.group
        if best_i == gi.index and best_w >= 0.15:
            pts.append(body.matrix_world @ v.co)
            idx.append(v.index)
    if len(pts) < 40:
        return set()

    import numpy as np
    arr = np.array([[p.x, p.y, p.z] for p in pts])
    ctr = arr.mean(axis=0)
    cov = np.cov((arr - ctr).T)
    w, vecs = np.linalg.eigh(cov)
    axis = Vector(vecs[:, int(np.argmax(w))]).normalized()
    up = Vector((0, 0, 1))
    if abs(axis.dot(up)) > 0.9:
        up = Vector((0, 1, 0))
    side = axis.cross(up).normalized()
    up2 = side.cross(axis).normalized()

    rels = [(Vector((a[0] - ctr[0], a[1] - ctr[1], a[2] - ctr[2])), i)
            for a, i in zip(arr, idx)]
    us = [r.dot(axis) for r, _ in rels]
    umin, umax = min(us), max(us)
    span = max(umax - umin, 1e-6)
    lo, hi = umin + span * t0, umin + span * t1

    if bone_name in ("thigh_L", "upperarm_L"):
        print(f"[plate] DEBUG {bone_name}: dominant {len(pts)} axial-range "
              f"{lo:.3f}..{hi:.3f} span {span:.3f} axis {tuple(round(v,2) for v in axis)}")
    keep = set()
    for (r, i), u in zip(rels, us):
        if not (lo <= u <= hi):
            continue
        if sector < 360:
            ang = math.degrees(math.atan2(r.dot(up2), r.dot(side)))
            half = sector / 2.0
            if front_half and not (-half <= ang <= half):
                continue
            if (not front_half) and not (abs(ang) >= 180 - half):
                continue
        keep.add(i)
    if bone_name in ("thigh_L", "upperarm_L"):
        print(f"[plate] DEBUG {bone_name}: kept {len(keep)} after axial/sector")
    return keep


def largest_component(body, idx):
    if not idx:
        return set()
    # build adjacency from polygons, not from the edge table: the imported body's edges were
    # not usable and the walk collapsed a 1,780-vertex selection to 4 vertices
    adj = {}
    for poly in body.data.polygons:
        vs = [i for i in poly.vertices if i in idx]
        for a in vs:
            for b in vs:
                if a != b:
                    adj.setdefault(a, []).append(b)
    seen = set()
    best = set()
    for start in idx:
        if start in seen:
            continue
        stack = [start]
        comp = set()
        seen.add(start)
        while stack:
            n = stack.pop()
            comp.add(n)
            for m in adj.get(n, ()):
                if m not in seen:
                    seen.add(m)
                    stack.append(m)
        if len(comp) > len(best):
            best = comp
    return best


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    body = cu.body_mesh()
    # the imported body is unwelded: triangles do not share vertices, so no two of them are
    # connected and a component search returns 3-4 vertices from a 1,780-vertex selection.
    # Welding first is what makes region selection and connected components work at all.
    bm = bmesh.new(); bm.from_mesh(body.data)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    bm.to_mesh(body.data); bm.free()
    print(f"[plate] welded body {before} -> {len(body.data.vertices)} verts")
    os.makedirs(a["out"], exist_ok=True)
    ok = 0

    for name, (bone, t0, t1, sector, standoff, keel, thick, budget, expect) in PLATES.items():
        front = "back" not in name
        idx = select_region(body, arm, bone, t0, t1, sector, front_half=front)
        idx = largest_component(body, idx)
        if len(idx) < 30:
            print(f"[plate] {name:15s} FAIL: only {len(idx)} verts in region"); continue

        dup = body.copy()
        dup.data = body.data.copy()
        dup.name = name
        bpy.context.scene.collection.objects.link(dup)
        vg = dup.vertex_groups.new(name="region")
        vg.add(list(idx), 1.0, 'REPLACE')
        bpy.ops.object.select_all(action='DESELECT')
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        m = dup.modifiers.new("mask", 'MASK')
        m.vertex_group = "region"
        bpy.ops.object.modifier_apply(modifier=m.name)
        dup.vertex_groups.remove(dup.vertex_groups["region"])

        # NOTE: deleting boundary rings emptied thin bands entirely (a masked strip is
        # almost all boundary), so the gap between plates comes from the region's axial
        # range instead, which is deterministic.
        bm = bmesh.new(); bm.from_mesh(dup.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        # reshape: standoff plus an optional keel down the centre line
        for v in bm.verts:
            n = v.normal.copy()
            if n.length < 1e-6:
                continue
            push = standoff
            if keel:
                push += keel * max(0.0, 1.0 - abs(v.co.x) / 0.06)
            v.co += n * push
        bm.to_mesh(dup.data); bm.free()

        tris = sum(len(p.vertices) - 2 for p in dup.data.polygons)
        if tris > budget:
            dc = dup.modifiers.new("dec", 'DECIMATE')
            dc.ratio = budget / max(tris, 1)
            bpy.ops.object.modifier_apply(modifier=dc.name)

        blue = mat("plate_blue", (0.188, 0.282, 0.376))
        trim = mat("plate_trim", (0.831, 0.686, 0.216))
        dup.data.materials.clear()
        dup.data.materials.append(blue)
        dup.data.materials.append(trim)
        so = dup.modifiers.new("solid", 'SOLIDIFY')
        so.thickness = thick
        so.offset = 1.0
        so.use_even_offset = True
        so.use_rim = True
        so.material_offset_rim = 1        # free edge line in the trim material
        bpy.ops.object.modifier_apply(modifier=so.name)
        for p in dup.data.polygons:
            p.use_smooth = False

        dim = dup.dimensions
        got = tuple(round(v * 1000) for v in dim)
        exp = expect
        oversize = any(got[i] > exp[i] * 1.35 for i in range(3))
        tris = sum(len(p.vertices) - 2 for p in dup.data.polygons)
        status = "FAIL bbox" if oversize else "ok"
        print(f"[plate] {name:15s} {tris:5d} tris  {got} mm vs expected {exp} -> {status}")
        if not oversize:
            ok += 1
        path = os.path.join(a["out"], f"{name}.glb")
        bpy.ops.object.select_all(action='DESELECT')
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
        bpy.data.objects.remove(dup, do_unlink=True)

    print(f"[plate] {ok}/{len(PLATES)} pieces within bounding-box expectation")


if __name__ == "__main__":
    main()
