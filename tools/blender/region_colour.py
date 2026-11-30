#!/usr/bin/env python3
"""region_colour.py — flat region colour by body zone, paired with the baked normal map.

Flat colour failed earlier because the sculpt had no surface detail: removing the texture left
a featureless blob. With a baked normal map that is no longer true. Flat region colour plus a
baked normal is the actual 2008 recipe, and it avoids two problems at once: the broken
concept projection, and the pose mismatch that makes projection land on background.

Colour is chosen by the height of each face, which is how the sheet is laid out: helm, cuirass,
belt, thigh, shin, boot.

  blender -b --python region_colour.py -- --unit unit.glb --out unit_col.glb
"""
import bpy, os, sys

import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

RES = 2048
# height fraction from the floor -> palette colour (forge blue, deep blue, gunmetal, gold)
BANDS = [
    (0.90, (0.188, 0.282, 0.376)),   # helm
    (0.78, (0.188, 0.282, 0.376)),   # shoulders / pauldrons
    (0.60, (0.188, 0.282, 0.376)),   # cuirass
    (0.52, (0.149, 0.161, 0.180)),   # belt
    (0.28, (0.282, 0.376, 0.471)),   # thighs
    (0.08, (0.282, 0.376, 0.471)),   # shins
    (0.00, (0.149, 0.161, 0.180)),   # boots
]
GOLD = (0.831, 0.686, 0.216)
VISOR = (0.520, 0.820, 0.900)


def accent(zf, normal, x_abs_frac):
    """The sheet's focal points: a lit visor and acid-gold trim on rims and edges.

    zf is height fraction, normal the world face normal, x_abs_frac the distance from the
    centreline as a fraction of height.
    """
    # visor: a narrow slit across the front of the helm, not a face patch
    if 0.872 <= zf <= 0.898 and normal.y < -0.55 and x_abs_frac < 0.055:
        return VISOR
    # gold: thin trim only - wide bands read as stripes, not edging
    if 0.800 <= zf <= 0.818 and x_abs_frac > 0.120:
        return GOLD
    if 0.536 <= zf <= 0.550:
        return GOLD
    if 0.306 <= zf <= 0.320:
        return GOLD
    return None


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_col.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def colour_for(zf):
    for lo, rgb in BANDS:
        if zf >= lo:
            return rgb
    return BANDS[-1][1]


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    ob = meshes[0]
    me = ob.data
    if not me.uv_layers:
        sys.exit("region_colour: unit has no UVs")

    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    zlo = min(p.z for p in pts)
    zhi = max(p.z for p in pts)
    H = max(zhi - zlo, 1e-6)

    img = np.zeros((RES, RES, 4), dtype=np.float32)
    img[:, :, 3] = 1.0
    uv = me.uv_layers.active.data
    drawn = 0
    for poly in me.polygons:
        c = ob.matrix_world @ poly.center
        zf = (c.z - zlo) / H
        n = (ob.matrix_world.to_3x3() @ poly.normal).normalized()
        xf = abs(c.x - (sum(p.x for p in pts) / len(pts))) / H
        rgb = accent(zf, n, xf) or colour_for(zf)
        uvs = [uv[li].uv for li in poly.loop_indices]
        for i in range(1, len(uvs) - 1):
            tri = [(uvs[0].x, uvs[0].y), (uvs[i].x, uvs[i].y), (uvs[i + 1].x, uvs[i + 1].y)]
            xs = [t[0] * RES for t in tri]; ys = [t[1] * RES for t in tri]
            x0, x1 = max(0, int(min(xs))), min(RES - 1, int(max(xs)) + 1)
            y0, y1 = max(0, int(min(ys))), min(RES - 1, int(max(ys)) + 1)
            if x1 < x0 or y1 < y0:
                continue
            px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, ay), (bx, by), (cx, cy) = [(t[0] * RES, t[1] * RES) for t in tri]
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-9:
                continue
            w0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / d
            w1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / d
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -0.001) & (w1 >= -0.001) & (w2 >= -0.001)
            if inside.any():
                img[y0:y1 + 1, x0:x1 + 1, :3][inside] = rgb
                drawn += 1
    # dilate into the gutter so UV seams do not sample black
    covered = img[:, :, :3].max(axis=2) > 0.01
    for _ in range(6):
        if covered.all():
            break
        pad = np.pad(img, ((1, 1), (1, 1), (0, 0)), mode="edge")
        pc = np.pad(covered, 1, constant_values=False)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = pad[1 + dy:1 + dy + RES, 1 + dx:1 + dx + RES]
            sc = pc[1 + dy:1 + dy + RES, 1 + dx:1 + dx + RES]
            fill = (~covered) & sc
            img[fill] = sh[fill]
            covered = covered | fill
    print(f"[col] rasterised {drawn} triangles; coverage {covered.mean()*100:.0f}%")

    out = bpy.data.images.new("region_colour", RES, RES, alpha=False)
    out.pixels = img.reshape(-1).tolist()
    path = os.path.join(os.path.dirname(a["out"]) or ".", "region_colour.png")
    out.filepath_raw = path
    out.file_format = 'PNG'
    out.save()

    # keep the baked normal map, replace only the colour
    mat = ob.data.materials[0] if ob.data.materials else None
    if mat is None or not mat.use_nodes:
        mat = bpy.data.materials.new("m"); mat.use_nodes = True
        ob.data.materials.append(mat)
    nt = mat.node_tree
    nrm_img = None
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image and 'normal' in n.image.name:
            nrm_img = n.image
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE':
            nt.nodes.remove(n)
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = out
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    if nrm_img:
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nrm_img
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        print("[col] normal map preserved")
    bsdf.inputs["Roughness"].default_value = 0.62

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
