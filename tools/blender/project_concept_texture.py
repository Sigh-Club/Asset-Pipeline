#!/usr/bin/env python3
"""project_concept_texture.py — put the concept art's own colours on the model.

The concept sheet is the reference for shape AND colour. This script box-projects the
four orthographic views (front/left/back/right) onto every mesh part by dominant face
normal, using one shared body-space bounding box so the atlas stays coherent across a
part kit.

Two defects found in review are handled here:
  * mapping the model bbox onto the whole canvas made faces outside the drawn figure
    sample the white background (the "missing material" patches) — each view is now
    cropped to the drawn figure and its background is filled by growing figure colour
    outward, so nothing can sample white;
  * the rifle sits outside the drawn silhouette, so it gets its own dark metal material
    instead of a projected trouser colour.

Usage:
  blender -b --python project_concept_texture.py -- --blend parts.blend \
      --views <dir> --out out/parts_projected.blend [--size 2048]
"""
import bpy, os, sys, numpy as np


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"blend": None, "views": None, "out": "/tmp/projected.blend", "size": 2048}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["size"] = int(a["size"])
    return a


def load_rgba(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return px


def figure_mask(px):
    return ~np.all(px[..., :3] > 0.90, axis=-1)


def crop_to_figure(px):
    m = figure_mask(px)
    if not m.any():
        return px
    ys, xs = np.where(m)
    return px[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def bleed_fill(px, iterations=600):
    """Grow figure colour over the background so stray UVs never sample white."""
    rgb = px[..., :3].copy()
    filled = figure_mask(px)
    for _ in range(iterations):
        if filled.all():
            break
        acc = np.zeros_like(rgb); cnt = np.zeros(filled.shape, dtype=np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sr = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            so = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
            acc += sr * so[..., None]; cnt += so
        grow = (~filled) & (cnt > 0)
        rgb[grow] = acc[grow] / cnt[grow][:, None]
        filled |= grow
    out = px.copy(); out[..., :3] = rgb; out[..., 3] = 1.0
    return out


def fit(px, tw, th):
    h, w = px.shape[:2]
    yi = np.linspace(0, h - 1, th).astype(np.int32)
    xi = np.linspace(0, w - 1, tw).astype(np.int32)
    return px[yi][:, xi]


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["blend"])
    parts = [o for o in bpy.context.scene.objects
             if o.type == 'MESH' and not o.name.lower().startswith(("high", "source"))]
    if not parts:
        raise SystemExit("no meshes to project onto")
    print(f"[parts] {len(parts)}: {[o.name for o in parts]}")

    for o in parts:
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        m = o.modifiers.new("tri", 'TRIANGULATE')
        m.min_vertices = 4
        bpy.ops.object.modifier_apply(modifier=m.name)
    print(f"[tri] total {sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in parts)} tris")

    size = a["size"]; half = size // 2
    atlas = np.zeros((size, size, 4), dtype=np.float32); atlas[..., 3] = 1.0
    for name, (row, col) in (("front", (0, 0)), ("back", (0, 1)), ("left", (1, 0)), ("right", (1, 1))):
        path = os.path.join(a["views"], f"{name}.png")
        if not os.path.exists(path):
            print(f"[atlas] missing {path}")
            continue
        px = fit(bleed_fill(crop_to_figure(load_rgba(path))), half, half)
        atlas[row * half:(row + 1) * half, col * half:(col + 1) * half] = px
        print(f"[atlas] {name} -> ({row},{col})")

    tex = bpy.data.images.new("concept_atlas", size, size, alpha=True)
    tex.pixels = atlas.reshape(-1).tolist(); tex.pack()
    atlas_path = os.path.join(os.path.dirname(a["out"]) or ".", "concept_atlas.png")
    tex.filepath_raw = atlas_path; tex.file_format = 'PNG'; tex.save()
    print(f"[atlas] saved {atlas_path}")

    concept = bpy.data.materials.new("concept_material")
    concept.use_nodes = True
    cb = concept.node_tree.nodes.get("Principled BSDF")
    cb.inputs["Roughness"].default_value = 0.65
    cb.inputs["Metallic"].default_value = 0.05
    ctex = concept.node_tree.nodes.new("ShaderNodeTexImage"); ctex.image = tex
    concept.node_tree.links.new(ctex.outputs[0], cb.inputs["Base Color"])

    weapon = bpy.data.materials.new("weapon_metal")
    weapon.use_nodes = True
    wb = weapon.node_tree.nodes.get("Principled BSDF")
    wb.inputs["Base Color"].default_value = (0.06, 0.06, 0.07, 1)
    wb.inputs["Metallic"].default_value = 0.85
    wb.inputs["Roughness"].default_value = 0.35

    from mathutils import Vector
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for o in parts:
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            for i in range(3):
                mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    sx = max(mx.x - mn.x, 1e-6); sy = max(mx.y - mn.y, 1e-6); sz = max(mx.z - mn.z, 1e-6)

    total = {}
    for o in parts:
        me = o.data
        # this part's own centre, in body space: side faces sample a vertical strip at
        # the part's centre instead of the gap between limbs in the sheet
        pmn = Vector((1e9,)*3); pmx = Vector((-1e9,)*3)
        for v in me.vertices:
            w = o.matrix_world @ v.co
            for i in range(3):
                pmn[i] = min(pmn[i], w[i]); pmx[i] = max(pmx[i], w[i])
        part_u = ((pmn.x + pmx.x) / 2 - mn.x) / sx
        me.materials.clear()
        me.materials.append(concept)
        me.materials.append(weapon)
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        uv = me.uv_layers.active.data
        counts = {}
        for poly in me.polygons:
            n = poly.normal
            # side views are a thin strip in the sheet, so projecting side faces from
            # them stretches a narrow band into streaks. Use the front view for every
            # forward-facing surface (including the sides) and the back view behind.
            ctr = o.matrix_world @ poly.center
            if (ctr.y - mn.y) / sy < 0.5:
                quad, key = (0, 0), "front"
            else:
                quad, key = (0, 1), "back"
            counts[key] = counts.get(key, 0) + 1
            c = o.matrix_world @ poly.center
            z = (c.z - mn.z) / sz
            if 0.46 < z < 0.60 and (c.y - mn.y) / sy < 0.20 and abs(c.x - (mn.x + mx.x) / 2) < sx * 0.26:
                poly.material_index = 1
            side_face = abs(n.x) > abs(n.y) * 1.5
            for li in poly.loop_indices:
                co = o.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                if side_face:
                    u = part_u; v = (co.z - mn.z) / sz
                else:
                    u = (co.x - mn.x) / sx; v = (co.z - mn.z) / sz
                if key == "back":
                    u = 1.0 - u
                inset = 0.015          # keep away from the quadrant edge
                u = min(max(u, inset), 1.0 - inset)
                v = min(max(v, inset), 1.0 - inset)
                uv[li].uv = ((quad[1] + u) * 0.5, (quad[0] + v) * 0.5)
        for k, v in counts.items():
            total[k] = total.get(k, 0) + v
        print(f"[uv] {o.name}: {counts}")

    print(f"[uv] total {total}")
    bpy.ops.wm.save_as_mainfile(filepath=a["out"])
    print("[ok] saved", a["out"])


if __name__ == "__main__":
    main()
