#!/usr/bin/env python3
"""project_concept_texture.py — put the concept art's own colours on the model.

The concept sheet is the reference for shape AND colour. This script box-projects the
four orthographic views (front/left/back/right) onto the mesh by dominant face normal,
building a 2x2 atlas, so the unit carries the concept's actual palette, panels and
markings instead of invented zone colours.

Usage:
  blender -b --python project_concept_texture.py -- --blend unit.blend \
      --views <dir> --out out/unit_projected.blend [--size 2048]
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
    """Pixels belonging to the drawn figure (the sheet background is white/near-white)."""
    rgb = px[..., :3]
    return ~np.all(rgb > 0.90, axis=-1)


def crop_to_figure(px):
    m = figure_mask(px)
    if not m.any():
        return px
    ys, xs = np.where(m)
    y0, y1 = ys.min(), ys.max() + 1
    x0, x1 = xs.min(), xs.max() + 1
    return px[y0:y1, x0:x1]


def bleed_fill(px, iterations=120):
    """Grow figure colour outward over the background so stray UVs never sample white.

    A box projection always puts some faces outside the drawn silhouette (the rifle,
    the far side of a limb). Filling the background with the nearest figure colour
    removes the white patches instead of masking them.
    """
    rgb = px[..., :3].copy()
    mask = figure_mask(px)
    filled = mask.copy()
    for _ in range(iterations):
        if filled.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            shifted_rgb = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            shifted_ok = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
            acc += shifted_rgb * shifted_ok[..., None]
            cnt += shifted_ok
        grow = (~filled) & (cnt > 0)
        rgb[grow] = acc[grow] / cnt[grow][:, None]
        filled |= grow
    out = px.copy()
    out[..., :3] = rgb
    out[..., 3] = 1.0
    return out


def fit(px, tw, th):
    """Nearest-neighbour fit of an RGBA array into tw x th."""
    h, w = px.shape[:2]
    yi = (np.linspace(0, h - 1, th)).astype(np.int32)
    xi = (np.linspace(0, w - 1, tw)).astype(np.int32)
    return px[yi][:, xi]


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["blend"])

    unit = bpy.data.objects.get("unit_low")
    if unit is None:
        meshes = [o for o in bpy.context.scene.objects
                  if o.type == 'MESH' and not o.name.lower().startswith(("high", "source"))]
        unit = meshes[0]
    for o in list(bpy.context.scene.objects):
        if o.type == 'MESH' and o is not unit:
            bpy.data.objects.remove(o, do_unlink=True)

    # triangulate: planar dissolve leaves n-gons that break shading and export
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    bpy.context.view_layer.objects.active = unit
    m = unit.modifiers.new("tri", 'TRIANGULATE')
    m.min_vertices = 4
    bpy.ops.object.modifier_apply(modifier=m.name)
    print(f"[tri] {sum(len(p.vertices)-2 for p in unit.data.polygons)} tris")

    # ---- atlas: front | back / left | right
    size = a["size"]
    half = size // 2
    atlas = np.zeros((size, size, 4), dtype=np.float32)
    atlas[..., 3] = 1.0
    order = [("front", (0, 0)), ("back", (0, 1)), ("left", (1, 0)), ("right", (1, 1))]
    for name, (row, col) in order:
        path = os.path.join(a["views"], f"{name}.png")
        if not os.path.exists(path):
            print(f"[atlas] missing {path}, skipping")
            continue
        raw = load_rgba(path)
        raw = crop_to_figure(raw)          # align to the drawn figure, not the canvas
        raw = bleed_fill(raw)              # no white background left to sample
        px = fit(raw, half, half)
        y0 = row * half
        x0 = col * half
        atlas[y0:y0 + half, x0:x0 + half] = px
        print(f"[atlas] {name} -> quadrant ({row},{col})")

    tex = bpy.data.images.new("concept_atlas", size, size, alpha=True)
    tex.pixels = atlas.reshape(-1).tolist()
    tex.pack()

    # ---- UVs by dominant face normal, box-projected into the matching quadrant
    me = unit.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv = me.uv_layers.active.data

    from mathutils import Vector
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in me.vertices:
        w = unit.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    sx = max(mx.x - mn.x, 1e-6); sy = max(mx.y - mn.y, 1e-6); sz = max(mx.z - mn.z, 1e-6)

    counts = {}
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        sign = n[ax]
        if ax == 1 and sign < 0:      quad, key = (0, 0), "front"
        elif ax == 1:                 quad, key = (0, 1), "back"
        elif ax == 0 and sign < 0:    quad, key = (1, 0), "left"
        elif ax == 0:                 quad, key = (1, 1), "right"
        else:                         quad, key = (0, 0), "front"
        counts[key] = counts.get(key, 0) + 1
        for li in poly.loop_indices:
            co = unit.matrix_world @ me.vertices[me.loops[li].vertex_index].co
            if key in ("front", "back"):
                u = (co.x - mn.x) / sx
                v = (co.z - mn.z) / sz
                if key == "back":
                    u = 1.0 - u
            else:
                u = (co.y - mn.y) / sy
                v = (co.z - mn.z) / sz
                if key == "right":
                    u = 1.0 - u
            u = min(max(u, 0.0), 0.999)
            v = min(max(v, 0.0), 0.999)
            uv[li].uv = ((quad[1] + u) * 0.5, (quad[0] + v) * 0.5)
    print(f"[uv] projected faces: {counts}")

    # concept material first so it owns slot 0, then the weapon slot
    mat = bpy.data.materials.new("concept_material")
    mat.use_nodes = True
    cbsdf = mat.node_tree.nodes.get("Principled BSDF")
    cbsdf.inputs["Roughness"].default_value = 0.65
    cbsdf.inputs["Metallic"].default_value = 0.05
    ctex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    ctex.image = tex
    mat.node_tree.links.new(ctex.outputs[0], cbsdf.inputs["Base Color"])
    me.materials.clear()
    me.materials.append(mat)
    for poly in me.polygons:
        poly.material_index = 0

    weapon = bpy.data.materials.new("weapon_metal")
    weapon.use_nodes = True
    wb = weapon.node_tree.nodes.get("Principled BSDF")
    wb.inputs["Base Color"].default_value = (0.06, 0.06, 0.07, 1)
    wb.inputs["Metallic"].default_value = 0.85
    wb.inputs["Roughness"].default_value = 0.35
    me.materials.append(weapon)
    widx = len(me.materials) - 1
    wz = (0.46, 0.60)   # narrow band: the rifle is held at chest height
    n_weapon = 0
    for poly in me.polygons:
        c = poly.center
        z = (c.z - mn.z) / sz
        y = (c.y - mn.y) / sy
        if wz[0] < z < wz[1] and y < 0.20 and abs(c.x - (mn.x + mx.x) / 2) < sx * 0.26:
            poly.material_index = widx
            n_weapon += 1
    print(f"[weapon] {n_weapon} faces assigned to weapon_metal")

    print(f"[materials] {[m.name for m in me.materials]}")

    bpy.ops.wm.save_as_mainfile(filepath=a["out"])
    print("[ok] saved", a["out"])


if __name__ == "__main__":
    main()
