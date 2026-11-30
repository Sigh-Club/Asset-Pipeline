#!/usr/bin/env python3
"""texel_colour.py — paint colour per texel in UV space, with plate seams.

Painting per face gave sawtooth edges on every accent: a face is a triangle, so a gold band
made of faces is a zigzag. Painting per texel with the surface position interpolated across
each triangle gives continuous boundaries at the texture's resolution instead.

Panel seams are drawn the same way — a dark line wherever the height crosses a plate boundary —
which supplies the cuirass segmentation the sculpt does not have.

  blender -b --python texel_colour.py -- --unit unit.glb --out unit_col.glb
"""
import bpy, os, sys

import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

RES = 2048
FORGE = (0.188, 0.282, 0.376)
DEEP = (0.282, 0.376, 0.471)
GUN = (0.149, 0.161, 0.180)
GOLD = (0.831, 0.686, 0.216)
VISOR = (0.520, 0.820, 0.900)
SEAM = (0.055, 0.062, 0.075)

# plate boundaries as height fractions: a dark seam is drawn just below each
SEAMS = ()


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_col.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def base_colour(zf, xf):
    if zf >= 0.86:
        return FORGE
    if zf >= 0.60:
        return FORGE
    if zf >= 0.52:
        return GUN
    if zf >= 0.08:
        return DEEP
    return GUN


def accent(zf, ny, xf):
    if 0.872 <= zf <= 0.900 and ny < -0.5 and xf < 0.060:
        return VISOR
    if 0.800 <= zf <= 0.820 and xf > 0.115:
        return GOLD
    if 0.534 <= zf <= 0.548:
        return GOLD
    if 0.304 <= zf <= 0.318:
        return GOLD
    return None


def near_seam(zf):
    return any(abs(zf - s) < 0.0035 for s in SEAMS)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    ob = meshes[0]
    me = ob.data
    if not me.uv_layers:
        sys.exit("texel_colour: unit has no UVs")

    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    zlo = min(p.z for p in pts)
    H = max(max(p.z for p in pts) - zlo, 1e-6)
    cx = sum(p.x for p in pts) / len(pts)

    img = np.zeros((RES, RES, 3), dtype=np.float32)
    uv = me.uv_layers.active.data
    mw = ob.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    drawn = 0

    for poly in me.polygons:
        n = (mw.to_3x3() @ poly.normal).normalized()
        uvs = [uv[li].uv for li in poly.loop_indices]
        vids = [me.loops[li].vertex_index for li in poly.loop_indices]
        for i in range(1, len(uvs) - 1):
            tri_uv = [(uvs[0].x, uvs[0].y), (uvs[i].x, uvs[i].y), (uvs[i + 1].x, uvs[i + 1].y)]
            tri_p = [verts[vids[0]], verts[vids[i]], verts[vids[i + 1]]]
            xs = [t[0] * RES for t in tri_uv]; ys = [t[1] * RES for t in tri_uv]
            x0, x1 = max(0, int(min(xs))), min(RES - 1, int(max(xs)) + 1)
            y0, y1 = max(0, int(min(ys))), min(RES - 1, int(max(ys)) + 1)
            if x1 < x0 or y1 < y0:
                continue
            px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, ay), (bx, by), (cxu, cyu) = [(t[0] * RES, t[1] * RES) for t in tri_uv]
            d = (by - cyu) * (ax - cxu) + (cxu - bx) * (ay - cyu)
            if abs(d) < 1e-9:
                continue
            w0 = ((by - cyu) * (px - cxu) + (cxu - bx) * (py - cyu)) / d
            w1 = ((cyu - ay) * (px - cxu) + (ax - cxu) * (py - cyu)) / d
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -0.001) & (w1 >= -0.001) & (w2 >= -0.001)
            if not inside.any():
                continue
            # interpolate world position per texel: this is what makes boundaries continuous
            wz = w0 * tri_p[0].z + w1 * tri_p[1].z + w2 * tri_p[2].z
            wx = w0 * tri_p[0].x + w1 * tri_p[1].x + w2 * tri_p[2].x
            zf = (wz - zlo) / H
            xf = np.abs(wx - cx) / H
            sub = img[y0:y1 + 1, x0:x1 + 1]
            flat = sub.reshape(-1, 3)
            idx = inside.reshape(-1)
            zfi = zf.reshape(-1)[idx]
            xfi = xf.reshape(-1)[idx]
            ny = n.y
            for k in range(len(zfi)):
                z_, x_ = float(zfi[k]), float(xfi[k])
                c = accent(z_, ny, x_) or base_colour(z_, x_)
                if near_seam(z_):
                    c = SEAM
                flat[k] = c
            # reshape on a slice returns a COPY: write it back or the atlas stays black
            sub[:] = flat.reshape(sub.shape)
            drawn += 1
    print(f"[tex] painted {drawn} triangles at texel resolution")

    covered = img.max(axis=2) > 0.01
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

    out = bpy.data.images.new("texel_colour", RES, RES, alpha=False)
    rgba = np.ones((RES, RES, 4), dtype=np.float32)
    rgba[:, :, :3] = img
    out.pixels = rgba.reshape(-1).tolist()
    path = os.path.join(os.path.dirname(a["out"]) or ".", "texel_colour.png")
    out.filepath_raw = path
    out.file_format = 'PNG'
    out.save()

    mat = ob.data.materials[0] if ob.data.materials else None
    if mat is None or not mat.use_nodes:
        mat = bpy.data.materials.new("m"); mat.use_nodes = True
        ob.data.materials.append(mat)
    nt = mat.node_tree
    nrm_img = next((n.image for n in nt.nodes
                    if n.type == 'TEX_IMAGE' and n.image and 'normal' in n.image.name), None)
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
    bsdf.inputs["Roughness"].default_value = 0.62

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
