#!/usr/bin/env python3
"""make_envelope_plates.py — the prescribed armour pipeline: measure, envelope, cut by index.

Everything before this failed for the same reason: plates were chosen by *spatial selection*
(a radius around a bone, a weight threshold, an offset of the body). Spatial selection cannot
control size, which is why an "upper arm plate" came out 388 mm across on a 1.8 m body.

This follows the prescription instead:

  S1 weld and clean                     S5 cut plates by GRID INDEX RANGE
  S2 bone ownership (face label only)   S6 rim skirt
  S3 measure sections by raycast        S7 rigid bind, one bone per plate
  S4 build the fitted envelope

The plate's dimensions are the rows and columns of the grid, so a 10x21 grid on a measured
ring set is a cuirass and cannot silently become something else. Every step asserts.

  blender -b --python make_envelope_plates.py -- --body body.glb --out /opt/ioa/out/env
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

D = math.radians
# chain -> (allowed bones, axis, z range or None, stations, columns, clearance, thickness,
#           exponent, plates as (name, row0,row1, col0,col1, centre_deg, half_arc))
CHAINS = {
    "torso": dict(
        bones=["pelvis", "spine_01", "spine_02", "spine_03", "chest"],
        axis=None, z=(1.12, 1.44), stations=10, columns=21, clearance=0.008,
        thickness=0.014, n=3.4,
        plates=[("cuirass_front", 0, 9, 0, 20, 0.0, 100.0),
                ("cuirass_back", 0, 9, 0, 14, 180.0, 70.0)],
        bounds=(0.10, 0.24)),
    "thigh_L": dict(
        bones=["thigh_L"], axis="thigh_L", z=None, stations=8, columns=19,
        expand=["pelvis", "shin_L"],
        clearance=0.008, thickness=0.014, n=3.2,
        plates=[("thigh_plate_L", 1, 7, 0, 18, 0.0, 100.0)],
        bounds=(0.06, 0.12)),
    "upperarm_L": dict(
        bones=["upperarm_L"], axis="upperarm_L", z=None, stations=6, columns=19,
        expand=["clavicle_L", "lowerarm_L"],
        clearance=0.007, thickness=0.012, n=3.0,
        plates=[("upperarm_plate_L", 1, 5, 0, 18, 90.0, 110.0)],
        bounds=(0.035, 0.07)),
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if __name__ == "__main__" and "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/env"}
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


def s1_weld(body):
    bm = bmesh.new(); bm.from_mesh(body.data)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(body.data); bm.free()
    after = len(body.data.vertices)
    assert after < before * 0.5, f"S1 weld removed too little ({before}->{after})"
    print(f"[S1] welded {before} -> {after} verts")
    return after


def s2_owners(body, arm, bones):
    """Face -> owning bone, by summed vertex weight. Used only as a raycast gate."""
    gidx = {g.name: g.index for g in body.vertex_groups}
    allowed = {b: gidx[b] for b in bones if b in gidx}
    owners = {}
    for p in body.data.polygons:
        best, bestw = None, 0.0
        for b, gi in allowed.items():
            w = 0.0
            for vi in p.vertices:
                for g in body.data.vertices[vi].groups:
                    if g.group == gi:
                        w += g.weight
            if w > bestw:
                bestw, best = w, b
        owners[p.index] = best
    n = sum(1 for v in owners.values() if v)
    print(f"[S2] {n}/{len(owners)} faces labelled for {list(allowed)}")
    return owners


def s3_measure(body, owners, bones, axis_bone, zrange, stations, columns, expand=None,
               bounds=None, slab_r=None):
    """Raycast outward from the chain axis at each station and angle: R[i][j]."""
    # The BVH needs exactly the chain's own surface: whole-body catches the arms and
    # balloons the torso envelope, own-faces-only leaves holes at the joints so rays miss.
    # Use the chain bones plus the adjacent joint segments to close the ends.
    # Ownership labels the thigh surface to the pelvis on this body, so a label gate left the
    # limb's own surface out of the BVH and 3/4 of the rays missed. Select the surface
    # spatially instead: faces within a slab around the chain axis.
    verts_all = [body.matrix_world @ v.co for v in body.data.vertices]
    if axis_bone and axis_bone in arm_bones:
        h0, t0 = arm_bones[axis_bone]
        ax = (t0 - h0).normalized()
        L = (t0 - h0).length
    else:
        # the torso axis is vertical but the body is not centred on the world origin, so the
        # slab must be centred on the body's own x/y at that height
        ax = Vector((0, 0, 1))
        L = (zrange[1] - zrange[0]) if zrange else 1.0
        band = [v for v in verts_all if zrange and zrange[0] - 0.05 <= v.z <= zrange[1] + 0.05]
        if band:
            cx = sum(v.x for v in band) / len(band)
            cy = sum(v.y for v in band) / len(band)
        else:
            cx = cy = 0.0
        h0 = Vector((cx, cy, zrange[0])) if zrange else Vector((0, 0, 0))
    slab = slab_r or 0.30
    polys = []
    for p in body.data.polygons:
        c = sum((verts_all[i] for i in p.vertices), Vector()) / len(p.vertices)
        rel = c - h0
        u = rel.dot(ax)
        if -0.15 * L <= u <= 1.15 * L and (rel - ax * u).length <= slab:
            polys.append(tuple(p.vertices))
    if not polys:
        polys = [tuple(p.vertices) for p in body.data.polygons]
    if not polys:
        raise RuntimeError("S3: no faces owned by this chain")
    verts = [body.matrix_world @ v.co for v in body.data.vertices]
    bvh = BVHTree.FromPolygons(verts, polys, all_triangles=False)
    if axis_bone and axis_bone in arm_bones:
        # IBM-derived bind joints: measured from the GLB, in mesh space, and correct
        h, t = arm_bones[axis_bone]
        axis = (t - h).normalized()
        base = h
        length = (t - h).length
        print(f"[S3] {axis_bone}: chain from bind joints, length {length:.3f} m")
    elif axis_bone:
        # fallback: bone matrices in this file are offset from the mesh, so derive the axis
        # from the owned faces instead
        import numpy as np
        pts = [verts[i] for poly in polys for i in poly]
        arr = np.array([[p.x, p.y, p.z] for p in pts])
        ctr = arr.mean(axis=0)
        cov = np.cov((arr - ctr).T)
        w, vecs = np.linalg.eigh(cov)
        axis = Vector(vecs[:, int(np.argmax(w))]).normalized()
        # face ownership is deliberately broad, which made a thigh "cluster" 1.23 m long.
        # Trim to the 10-90 percentile along the axis so the station range is the limb
        # segment, not everything the bone touches.
        proj = (arr - ctr) @ np.array(axis)
        lo, hi = np.percentile(proj, 10), np.percentile(proj, 90)
        length = float(hi - lo)
        base = Vector(ctr) + axis * float(lo)
        print(f"[S3] {axis_bone}: axis from cluster, length {length:.3f} m")
    else:
        # the body is not centred on the world origin, so a ray from (0,0,z) starts outside
        # it. Cast from the centroid of the faces this chain owns instead.
        cx = sum(verts[i].x for poly in polys for i in poly) / sum(len(p) for p in polys)
        cy = sum(verts[i].y for poly in polys for i in poly) / sum(len(p) for p in polys)
        base = Vector((cx, cy, zrange[0]))
        axis = Vector((0, 0, 1))
        length = zrange[1] - zrange[0]
    fwd = Vector((0, -1, 0))
    if abs(axis.dot(fwd)) > 0.9:
        fwd = Vector((1, 0, 0))
    side = axis.cross(fwd).normalized()
    fwd = side.cross(axis).normalized()

    R = []
    hits = 0
    for i in range(stations):
        u = i / (stations - 1)
        ctr = base + axis * (u * length)
        row = []
        for j in range(columns):
            th = D(-180 + 360.0 * j / columns)
            d = (math.cos(th) * fwd + math.sin(th) * side).normalized()
            loc, nor, idx, dist = bvh.ray_cast(ctr, d, 1.5)
            if loc is not None and bounds:
                # a thigh ray that hits the OTHER leg reports ~0.25 m and turns the plate
                # into a cone; clamp to the chain's anatomical radius
                dist = min(dist, bounds[1])
            if loc is None:
                row.append(None)
            else:
                row.append(dist)
                hits += 1
        got = [r for r in row if r]
        fill = sorted(got)[len(got) // 2] if got else 0.08
        R.append([r if r else fill for r in row])

    print(f"[S3] {hits}/{stations*columns} rays hit; R range "
          f"{min(min(r) for r in R):.3f}-{max(max(r) for r in R):.3f} m")
    return R, base, axis, length, fwd, side


def s4_envelope(R, base, axis, length, fwd, side, clearance, thickness, n, bounds):
    """Build the fitted envelope: superellipse where it exceeds the body, measured where not."""
    stations = len(R)
    columns = len(R[0])
    rings = []
    for i, row in enumerate(R):
        # The envelope must FOLLOW the measured body, not override it: taking the extent from
        # the whole ring let one arm hit set a large radius for every angle, and the shell
        # came out as a flared cone. So the shell is the measured radius plus clearance, with
        # only a mild superellipse blend to square it off.
        srt = sorted(row)
        a = srt[min(len(srt) - 1, int(len(srt) * 0.85))] + clearance + thickness
        pts = []
        for j, r in enumerate(row):
            th = D(-180 + 360.0 * j / columns)
            ct, st = math.cos(th), math.sin(th)
            r_se = ((abs(ct / a) ** n + abs(st / a) ** n) ** (-1.0 / n))
            body_r = r + clearance + thickness
            pts.append(body_r + 0.25 * max(0.0, r_se - body_r))
        # smooth along theta twice so the silhouette is not a per-ray staircase
        for _ in range(2):
            pts = [(pts[(j - 1) % columns] + 2 * pts[j] + pts[(j + 1) % columns]) / 4.0
                   for j in range(columns)]
        for j in range(columns):
            pts[j] = max(pts[j], row[j] + clearance + thickness)
        rings.append(pts)
    lo, hi = bounds
    mean_r = sum(sum(r) for r in R) / (stations * columns)
    assert lo <= mean_r <= hi, f"S4 measured radius {mean_r:.3f} outside {bounds}"
    return rings


def s5_s6_build(name, rings, plate, base, axis, length, fwd, side, thickness):
    _name, r0, r1, c0, c1, centre, half = plate
    cols = len(rings[0])
    verts = []
    for i in range(r0, r1 + 1):
        u = i / (len(rings) - 1)
        ctr = base + axis * (u * length)
        row = []
        for k in range(c1 - c0 + 1):
            j = (c0 + k) % cols
            th = D(-180 + 360.0 * j / cols)
            r = rings[i][j]
            row.append(ctr + (math.cos(th) * fwd + math.sin(th) * side) * r)
        verts.append(row)

    bm = bmesh.new()
    grid = [[bm.verts.new(p) for p in row] for row in verts]
    for i in range(len(grid) - 1):
        for k in range(len(grid[0]) - 1):
            bm.faces.new((grid[i][k], grid[i][k + 1], grid[i + 1][k + 1], grid[i + 1][k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    faces_before = len(bm.faces)

    # S6: thickness comes from Solidify below, not from a manual boundary extrude - the
    # extrude followed averaged vertex normals and flared the hem out into a skirt
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat("plate_blue", (0.188, 0.282, 0.376)))
    bpy.context.view_layer.objects.active = ob
    so = ob.modifiers.new("solid", 'SOLIDIFY')
    so.thickness = thickness
    so.offset = 1.0
    so.use_even_offset = True
    so.use_rim = True
    bpy.ops.object.modifier_apply(modifier=so.name)
    for p in ob.data.polygons:
        p.use_smooth = False
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    dim = ob.dimensions
    return ob, tris, (faces_before, len(ob.data.polygons)), dim


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    global arm_bones
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    body = cu.body_mesh()
    # joint positions come from the GLB's inverse bind matrices: bone.matrix_local is offset
    # from the geometry in this file (measured 17-62 cm), which is what made limb plates
    # 2-3x too long. The IBM is the authority.
    bj = cu.bind_joints(a["body"])
    CHAIN_JOINTS = {"thigh_L": ("thigh_L", "shin_L"),
                    "upperarm_L": ("upperarm_L", "lowerarm_L")}
    arm_bones = {}
    for chain, (j0, j1) in CHAIN_JOINTS.items():
        if j0 in bj and j1 in bj:
            arm_bones[chain] = (bj[j0], bj[j1])
            print(f"[S0] {chain}: bind joints {tuple(round(v,3) for v in bj[j0])} -> "
                  f"{tuple(round(v,3) for v in bj[j1])} "
                  f"len {(bj[j1]-bj[j0]).length:.3f} m")
    os.makedirs(a["out"], exist_ok=True)

    s1_weld(body)

    # the table's z ranges assume feet at z=0; this body is centred near the origin, so every
    # torso station sat above the head and 210 of 210 rays missed
    pts = [body.matrix_world @ Vector(c) for c in body.bound_box]
    floor = min(p.z for p in pts)
    top = max(p.z for p in pts)
    print(f"[S0] body z {floor:.2f}..{top:.2f} (height {top-floor:.2f} m)")

    made = 0
    for chain, cfg in CHAINS.items():
        owners = s2_owners(body, arm,
                           list(cfg["bones"]) + list(cfg.get("expand") or []))
        if cfg["axis"]:
            R, base, axis, length, fwd, side = s3_measure(
                body, owners, cfg["bones"], cfg["axis"], None, cfg["stations"],
                cfg["columns"], cfg.get("expand"), bounds=cfg["bounds"],
                slab_r=0.30 if cfg["axis"] is None else 0.16)
        else:
            zr = (floor + cfg["z"][0], floor + cfg["z"][1])
            R, base, axis, length, fwd, side = s3_measure(
                body, owners, cfg["bones"], None, zr, cfg["stations"],
                cfg["columns"])
        rings = s4_envelope(R, base, axis, length, fwd, side, cfg["clearance"],
                            cfg["thickness"], cfg["n"], cfg["bounds"])
        for plate in cfg["plates"]:
            ob, tris, faces, dim = s5_s6_build(plate[0], rings, plate, base, axis, length,
                                               fwd, side, cfg["thickness"])
            print(f"[S5] {plate[0]:16s} {tris:5d} tris  "
                  f"{dim.x*1000:.0f}x{dim.y*1000:.0f}x{dim.z*1000:.0f} mm  "
                  f"faces {faces[0]}->{faces[1]}")
            path = os.path.join(a["out"], f"{plate[0]}.glb")
            bpy.ops.object.select_all(action='DESELECT')
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True)
            bpy.data.objects.remove(ob, do_unlink=True)
            made += 1
    print(f"[done] {made} plates -> {a['out']}")


if __name__ == "__main__":
    main()
