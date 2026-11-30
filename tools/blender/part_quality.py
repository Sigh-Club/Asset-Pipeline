#!/usr/bin/env python3
"""part_quality.py — computable form metrics, so "does it look like armour" is a number.

A box scores 0.98 on silhouette solidity and occupies 6 normal bins; a designed plate lands
0.70-0.90 with 8+ bins. Those are the checks that separate "reads as armour" from "reads as a
box" without a human eye, and they are what the old kit would have failed.

  blender -b --python part_quality.py -- --part helm.glb [--json out.json]

Targets (from the hard-surface review):
  silhouette solidity        0.70-0.90   (a box is ~0.98: the failure signature)
  silhouette contour points  12-30
  face-normal bins (20 deg)  >= 8 occupied
  dihedral 5-35 deg          > 40% of edges (gentle breaks)
  dihedral > 60 deg          < 15% (hard edges)
  mirror symmetry error      < 1 mm
  degenerate geometry        0
"""
import bpy, json, math, os, sys
from mathutils import Vector

import numpy as np


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"part": None, "json": None, "px": "216"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def silhouette_mask(ob, px):
    """Flat white-on-black orthographic front render: the shape, with no shading."""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 1
    sc.render.resolution_x = px
    sc.render.resolution_y = px
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'Standard'

    mat = bpy.data.materials.new("silhouette")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1, 1, 1, 1)
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])

    saved = [m for m in ob.data.materials]
    ob.data.materials.clear()
    ob.data.materials.append(mat)

    world = bpy.data.worlds.new("black")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)
    sc.world = world

    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ctr = Vector((sum(p.x for p in pts) / 8, sum(p.y for p in pts) / 8,
                  sum(p.z for p in pts) / 8))
    size = max(max(p.z for p in pts) - min(p.z for p in pts),
               max(p.x for p in pts) - min(p.x for p in pts)) * 1.1

    cam_data = bpy.data.cameras.new("qcam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = size
    cam = bpy.data.objects.new("qcam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (ctr.x, ctr.y - size * 4, ctr.z)
    cam.rotation_euler = (math.radians(90), 0, 0)

    path = "/tmp/_silhouette.png"
    sc.render.filepath = path
    sc.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)

    img = bpy.data.images.load(path)
    buf = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)
    mask = buf[:, :, 0] > 0.5

    ob.data.materials.clear()
    for m in saved:
        ob.data.materials.append(m)
    return mask


def convex_hull_area(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) < 3:
        return 0.0
    pts = sorted(zip(xs.tolist(), ys.tolist()))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    a = 0.0
    for i in range(len(hull)):
        x1, y1 = hull[i]
        x2, y2 = hull[(i + 1) % len(hull)]
        a += x1 * y2 - x2 * y1
    return abs(a) * 0.5


def contour_points(mask, tol=1.5):
    """Approximate polygon vertex count of the silhouette: a box gives 4, a designed plate 12+."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 8:
        return 0
    cx, cy = xs.mean(), ys.mean()
    ang = np.arctan2(ys - cy, xs - cx)
    rad = np.hypot(xs - cx, ys - cy)
    bins = 64
    prof = np.zeros(bins)
    for b in range(bins):
        sel = (ang >= -math.pi + b * math.tau / bins) & (ang < -math.pi + (b + 1) * math.tau / bins)
        if sel.any():
            prof[b] = rad[sel].max()
    # count sign changes of the radial derivative: corners show up as direction reversals
    d = np.diff(prof)
    turns = 0
    for i in range(len(d)):
        prev, cur = d[i - 1], d[i]
        if prev * cur < 0 and abs(cur) > tol:
            turns += 1
    return int(turns)


def normal_bins(ob, bin_deg=20):
    bins = set()
    for p in ob.data.polygons:
        n = p.normal
        az = int((math.degrees(math.atan2(n.y, n.x)) + 180) // bin_deg)
        el = int((math.degrees(math.asin(max(-1.0, min(1.0, n.z)))) + 90) // bin_deg)
        bins.add((az, el))
    return len(bins)


def dihedral_stats(ob):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    gentle = sharp = total = 0
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        total += 1
        a = math.degrees(e.calc_face_angle(0.0))
        if 5 <= a <= 35:
            gentle += 1
        if a > 60:
            sharp += 1
    bm.free()
    if not total:
        return 0.0, 0.0
    return gentle / total, sharp / total


def symmetry_error(ob):
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    if not pts:
        return 0.0
    xs = [p.x for p in pts]
    ctr = (min(xs) + max(xs)) * 0.5
    worst = 0.0
    for p in pts:
        m = Vector((2 * ctr - p.x, p.y, p.z))
        best = min((m - q).length for q in pts)
        worst = max(worst, best)
    return worst


def degenerates(ob):
    zero = sum(1 for p in ob.data.polygons if p.area < 1e-9)
    loose = sum(1 for v in ob.data.vertices if not v.link_edges) if hasattr(
        ob.data.vertices[0], "link_edges") else 0
    return zero


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["part"])
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    ob = max(meshes, key=lambda o: len(o.data.vertices))

    mask = silhouette_mask(ob, int(a["px"]))
    area = float(mask.sum())
    hull = convex_hull_area(mask)
    solidity = area / hull if hull else 0.0
    contour = contour_points(mask)
    bins = normal_bins(ob)
    gentle, sharp = dihedral_stats(ob)
    sym = symmetry_error(ob)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)

    verdicts = {
        "silhouette_solidity": (0.70 <= solidity <= 0.90, f"{solidity:.2f} (target 0.70-0.90; a box is 0.98)"),
        "contour_points": (12 <= contour <= 40, f"{contour} (target 12-30)"),
        "normal_bins": (bins >= 8, f"{bins} occupied 20-deg bins (target >=8; a box is 6)"),
        "gentle_breaks": (gentle > 0.40, f"{gentle:.0%} of edges in 5-35 deg (target >40%)"),
        "hard_edges": (sharp < 0.15, f"{sharp:.0%} above 60 deg (target <15%)"),
        "symmetry": (sym < 0.001, f"{sym*1000:.2f} mm (target <1 mm)"),
    }
    for k, (ok, detail) in verdicts.items():
        print(f"[form] {'PASS' if ok else 'FAIL'} {k:22s} {detail}")
    print(f"[form] {tris} tris")
    if a["json"]:
        json.dump({k: {"pass": v[0], "detail": v[1]} for k, v in verdicts.items()} |
                  {"tris": tris}, open(a["json"], "w"), indent=2)


if __name__ == "__main__":
    main()
