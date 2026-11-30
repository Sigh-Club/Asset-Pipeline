#!/usr/bin/env python3
"""formlib.py — the one primary-volume generator for the kit.

The part library was stacked beveled cubes: a box helm with a box visor, a cuirass of three
slabs, box pauldrons. That reads as a box at 88-216 px because a box offers three visible
planes and one silhouette.

The replacement is a station table: (height, half-width, half-depth, superellipse exponent,
front offset) rows lofted into a continuous surface. A superellipse exponent between 2.2 and
3.0 gives the squared-off but curved cross-section real plate has, and the exponent varying
with height is what makes a helm taper and a cuirass narrow at the waist.

Everything else - lames, rims, ridges, grooves - is a feature layered on that volume, which
is how the answer ranked it: ~45% of the budget on the silhouette loft, ~25% on silhouette
steps, ~15% bevels, ~10% grooves, ~5% bolts.

  from formlib import loft, superellipse_ring, add_rim, add_lame, add_ridge
"""
import bmesh
import math
from mathutils import Vector


def superellipse_ring(a, b, n=2.5, segs=14, z=0.0, front_shift=0.0, flare=0.0):
    """One cross-section. n=2 is an ellipse, n>2 squares it off, n>>2 approaches a box.

    Plate armour cross-sections sit around 2.2-3.0: flat faces with rounded corners. A cube
    is the n=infinity case, which is exactly what the old kit was.
    """
    pts = []
    for i in range(segs):
        t = (i / segs) * math.tau
        ct, st = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(ct) ** (2.0 / n), ct)
        y = b * math.copysign(abs(st) ** (2.0 / n), st)
        # front is -Y; a positive front_shift pushes the breastplate forward
        y -= front_shift
        if flare:
            x *= 1.0 + flare * (1.0 - abs(st))
        pts.append(Vector((x, y, z)))
    return pts


def loft(bm, stations, segs=14, cap_bottom=True, cap_top=True):
    """Bridge a table of cross-sections into a shell.

    stations: list of dicts with z, a, b, n, front (and optional flare).
    """
    rings = []
    for s in stations:
        pts = superellipse_ring(s["a"], s["b"], s.get("n", 2.5), segs, s["z"],
                                s.get("front", 0.0), s.get("flare", 0.0))
        rings.append([bm.verts.new(p) for p in pts])
    for lo, hi in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    if cap_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top:
        bm.faces.new(rings[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return rings


def add_rim(bm, rings, out=0.012, down=0.015):
    """Extrude the bottom ring outward and down: the lip that reads as a plate edge."""
    ring = rings[0]
    new = []
    for v in ring:
        nv = bm.verts.new(Vector((v.co.x * (1.0 + out / max(abs(v.co.x), 1e-3)),
                                  v.co.y * (1.0 + out / max(abs(v.co.y), 1e-3)),
                                  v.co.z - down)))
        new.append(nv)
    for i in range(len(ring)):
        j = (i + 1) % len(ring)
        bm.faces.new((ring[i], ring[j], new[j], new[i]))
    return new


def add_lame(bm, centre, a, b, height, n=2.6, segs=12, tilt=0.0):
    """A stacked plate below a dome: each tier 70% of the previous width, overlapping.

    This is what makes a pauldron read as layered armour rather than one lump.
    """
    z0 = centre.z
    stations = [
        {"z": z0, "a": a, "b": b, "n": n},
        {"z": z0 + height * 0.5, "a": a * 0.98, "b": b * 0.98, "n": n},
        {"z": z0 + height, "a": a * 0.86, "b": b * 0.86, "n": n,
         "front": tilt},
    ]
    return loft(bm, stations, segs, cap_bottom=True, cap_top=True)


def add_ridge(bm, rings, amount=0.02, axis='front'):
    """Displace the front (or top) centre line outward with a Gaussian falloff.

    A breastplate has a ridge; a box does not. This is the cheapest silhouette break there is.
    """
    for idx, ring in enumerate(rings):
        t = idx / max(1, len(rings) - 1)
        w = math.exp(-((t - 0.5) ** 2) / 0.06)      # peaks mid-height, fades at the ends
        for v in ring:
            if axis == 'front' and v.co.y < 0:
                if abs(v.co.x) < 0.02:
                    v.co.y -= amount * w
            elif axis == 'top' and v.co.z > 0:
                if abs(v.co.x) < 0.02:
                    v.co.z += amount * w


def bevel_silhouette(bm, width, min_angle_deg=55.0):
    """Bevel only the edges sharp enough to matter on the silhouette.

    A 2-segment bevel on every edge is +200 tris for nothing; the answer's rule is 1 segment,
    silhouette edges only. Below ~1 px at the target size a bevel is wasted geometry.
    """
    edges = [e for e in bm.edges if len(e.link_faces) == 2
             and e.calc_face_angle(0.0) > math.radians(min_angle_deg)]
    if edges:
        bmesh.ops.bevel(bm, geom=edges, offset=width, segments=1,
                        affect='EDGES', clamp_overlap=True)


def panel_groove(bm, z, depth=0.004, width=0.006):
    """A horizontal recessed line: reads as a plate seam without a texture."""
    edges = [e for e in bm.edges
             if abs((e.verts[0].co.z + e.verts[1].co.z) * 0.5 - z) < 0.004
             and abs(e.verts[0].co.z - e.verts[1].co.z) < 0.01]
    if edges:
        res = bmesh.ops.inset_region(bm, faces=list({f for e in edges for f in e.link_faces}),
                                     thickness=width, depth=-depth, use_even_offset=True)
    return edges


def finish(bm, name, material=None):
    """Triangulate for export and report the budget."""
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method='SHORT_EDGE',
                          ngon_method='BEAUTY')
    me = bpy.data.meshes.new(name) if (bpy := __import__("bpy")) else None
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if material:
        me.materials.append(material)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    return ob, tris
