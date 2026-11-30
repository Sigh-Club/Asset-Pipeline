#!/usr/bin/env python3
"""make_helmet_v2.py — a parametric hard-surface helm with real form, at 2009 budgets.

The v1 helm was a beveled box: at 216 px on the board camera (1 px ≈ 8.3 mm) a box reads as
a box, which is why the unit did not look like the sheet. This builds the form the sheet
actually describes — a faceted full-face helm with a brow ridge, a recessed visor slit and
angled cheek plates — as separate components, with chamfers sized from the projected pixel.

Geometry is a lofted octagonal shell (cross-sections vary with height) so the silhouette
tapers like a helmet rather than a crate, plus separate brow, visor and cheek components.
Everything is parametric so a faction variant is a parameter set, not a new script.

  blender -b --python make_helmet_v2.py -- --out out/parts/helm_v2.glb [--width 0.24]
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

# helm proportions for a 1.80 m figure, metres
P = {
    "height": 0.27,      # crown to jaw line
    "width": 0.235,      # ear to ear
    "depth": 0.265,      # brow to occiput
    "bevel": 0.008,      # 1 px at 216 px on the board camera
    "visor_w": 0.155,
    "visor_h": 0.032,
    "visor_z": 0.60,     # fraction of helm height
    "cheek_w": 0.055,
    "cheek_h": 0.10,
}
# cross-sections: (z fraction, half width, half depth, y offset) - the taper is the form
RINGS = [
    (0.00, 0.86, 0.80, 0.000),   # jaw line
    (0.18, 0.96, 0.92, -0.004),  # cheeks
    (0.42, 1.00, 1.00, -0.006),  # widest, brow
    (0.66, 0.95, 0.96, -0.002),  # upper skull
    (0.86, 0.80, 0.82, 0.004),   # crown taper
    (1.00, 0.52, 0.56, 0.010),   # crown
]
SIDES = 10


def octagon(hw, hd, yo, z):
    """A rounded-rectangle cross-section: 10 points, front flatter than the back."""
    pts = []
    for i in range(SIDES):
        a = (i / SIDES) * math.tau + math.pi / SIDES
        cx, sy = math.cos(a), math.sin(a)
        # flatten the front (negative y) so the face is not a cone
        fy = 0.82 if sy < 0 else 1.0
        pts.append(Vector((cx * hw, sy * hd * fy + yo, z)))
    return pts


def loft(bm, rings):
    prev = None
    for ring in rings:
        cur = [bm.verts.new(p) for p in ring]
        if prev:
            for i in range(len(cur)):
                j = (i + 1) % len(cur)
                bm.faces.new((prev[i], prev[j], cur[j], cur[i]))
        prev = cur
    # cap the crown
    bm.faces.new(list(reversed(prev)))
    return prev


def build(params):
    h, w, d = params["height"], params["width"], params["depth"]
    bm = bmesh.new()
    rings = [octagon(w * 0.5 * r[1], d * 0.5 * r[2], r[3] * d, r[0] * h) for r in RINGS]
    loft(bm, rings)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # chamfer every edge by the projected-pixel bevel so highlights catch like plate
    bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=params["bevel"],
                    segments=1, affect='EDGES', clamp_overlap=True)
    me = bpy.data.meshes.new("helm_shell")
    bm.to_mesh(me); bm.free()
    shell = bpy.data.objects.new("helm_shell", me)
    bpy.context.scene.collection.objects.link(shell)
    return shell


def box(name, sx, sy, sz, loc, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    bev = ob.modifiers.new("bevel", 'BEVEL')
    bev.width = P["bevel"] * 0.7
    bev.segments = 1
    bpy.ops.object.modifier_apply(modifier=bev.name)
    return ob


def mat(name, rgb, metallic=0.0, rough=0.6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    return m


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = "/tmp/helm_v2.glb"
    for i, v in enumerate(argv):
        if v == "--out":
            out = argv[i + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)

    shell = build(P)
    parts = [shell]
    h, d = P["height"], P["depth"]
    # brow ridge: a raised band across the face, the strongest read at small size
    parts.append(box("helm_brow", P["width"] * 0.92, 0.030, 0.022,
                     (0, -d * 0.46, h * 0.66)))
    # recessed visor slit: a gold bar set back inside the brow
    parts.append(box("helm_visor", P["visor_w"], 0.016, P["visor_h"],
                     (0, -d * 0.44, h * P["visor_z"])))
    # cheek plates, angled so they follow the jaw rather than standing square
    for sgn, name in ((1, "helm_cheek_L"), (-1, "helm_cheek_R")):
        parts.append(box(name, P["cheek_w"], 0.026, P["cheek_h"],
                         (sgn * P["width"] * 0.34, -d * 0.30, h * 0.30),
                         rot=(0, math.radians(sgn * 9), math.radians(sgn * 6))))
    # neck guard flaring at the back
    parts.append(box("helm_neck", P["width"] * 0.78, 0.026, 0.055,
                     (0, d * 0.36, h * 0.06), rot=(math.radians(-16), 0, 0)))

    mats = {
        "forge_blue": mat("forge_blue", (0.188, 0.282, 0.376)),
        "acid_gold": mat("acid_gold", (0.831, 0.686, 0.216), metallic=1.0, rough=0.35),
        "gunmetal": mat("gunmetal", (0.149, 0.161, 0.180), metallic=0.8, rough=0.45),
    }
    for p in parts:
        p.data.materials.append(mats["forge_blue"])
    parts[2].data.materials.clear(); parts[2].data.materials.append(mats["acid_gold"])
    for p in parts[3:5]:
        p.data.materials.clear(); p.data.materials.append(mats["gunmetal"])
    parts[5].data.materials.clear(); parts[5].data.materials.append(mats["gunmetal"])

    bpy.ops.object.select_all(action='SELECT')
    bpy.context.view_layer.objects.active = shell
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = "helm_v2"

    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    dim = ob.dimensions
    print(f"[helm] {tris} tris, {dim.x*1000:.0f}x{dim.y*1000:.0f}x{dim.z*1000:.0f} mm "
          f"(head budget 948, bevel {P['bevel']*1000:.0f} mm = 1 px at 216 px)")
    print(f"[helm] vertices {len(ob.data.vertices)}, components joined 6")

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True)
    print(f"[ok] {out} ({os.path.getsize(out)/1e3:.0f} kB)")


if __name__ == "__main__":
    main()
