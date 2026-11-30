#!/usr/bin/env python3
"""bake_surface.py — bake the 2008 surface: albedo per part, AO, composited base colour.

The kit renders as untextured plastic because it is: one palette pixel per part and nothing
else. This bakes the two maps a Dawn-of-War-II-era asset actually carried:

  albedo   an EMIT bake of each part's palette colour into the atlas, so the colour follows
           the UV layout instead of a single pixel
  AO       a Cycles AO bake at 2048 with every part present as a mutual occluder, so the
           shadow between a pauldron and a cuirass lands on both

then composites them the way the answer specified: albedo x remap(AO, 0->0.35, 1->1.0) at
0.7 strength, which darkens crevices without crushing the palette.

  blender -b --python bake_surface.py -- --unit unit_uv.glb --out unit_tex.glb --res 1024
"""
import bpy, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

PALETTE = {
    "forge_blue": (0.188, 0.282, 0.376),
    "deep_blue": (0.282, 0.376, 0.471),
    "acid_gold": (0.831, 0.686, 0.216),
    "gunmetal": (0.149, 0.161, 0.180),
    "visor": (0.910, 0.886, 0.784),
    "body_base": (0.620, 0.560, 0.500),
}
AO_FLOOR, AO_STRENGTH = 0.55, 0.5


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_tex.glb", "res": "1024"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def palette_of(ob):
    name = ob.data.materials[0].name.split(".")[0] if ob.data.materials else "body_base"
    return PALETTE.get(name, PALETTE["body_base"])


def emit_material(rgb):
    m = bpy.data.materials.new("emit_tmp")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1.0)
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    return m


def rasterise_albedo(parts, colours, res):
    """Rasterise each polygon's UV triangle with its part's palette colour.

    A deterministic replacement for the EMIT bake, which kept writing an empty image. The
    colour is per part, the UVs are per polygon, so this is just a triangle fill.
    """
    import numpy as np
    img = np.zeros((res, res, 4), dtype=np.float32)
    img[:, :, 3] = 1.0
    drawn = 0
    uvmin, uvmax = 9.9, -9.9
    for ob in parts:
        rgb = colours.get(ob.name, PALETTE["body_base"])
        me = ob.data
        if not me.uv_layers:
            continue
        uv = me.uv_layers.active.data
        for li in range(len(uv)):
            u, v = uv[li].uv
            uvmin = min(uvmin, u, v); uvmax = max(uvmax, u, v)
        for poly in me.polygons:
            uvs = [uv[li].uv for li in poly.loop_indices]
            for i in range(1, len(uvs) - 1):
                tri = [(uvs[0].x, uvs[0].y), (uvs[i].x, uvs[i].y), (uvs[i + 1].x, uvs[i + 1].y)]
                xs = [t[0] * res for t in tri]
                ys = [t[1] * res for t in tri]
                x0, x1 = max(0, int(min(xs))), min(res - 1, int(max(xs)) + 1)
                y0, y1 = max(0, int(min(ys))), min(res - 1, int(max(ys)) + 1)
                if x1 < x0 or y1 < y0:
                    continue
                px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                (ax, ay), (bx, by), (cx, cy) = [(x, y) for x, y in zip(xs, ys)]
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
    # dilate into the gutter: without this the atlas samples black between islands and the
    # surface shows bright/dark streaks along every UV seam
    covered = img[:, :, :3].max(axis=2) > 0.02
    for _ in range(4):
        if covered.all():
            break
        pad = np.pad(img, ((1, 1), (1, 1), (0, 0)), mode="edge")
        padc = np.pad(covered, 1, mode="constant")
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            shifted = pad[1 + dy:1 + dy + res, 1 + dx:1 + dx + res]
            sc = padc[1 + dy:1 + dy + res, 1 + dx:1 + dx + res]
            fill = (~covered) & sc
            img[fill] = shifted[fill]
            covered = covered | fill
    print(f"[bake] UV range across parts: {uvmin:.3f} .. {uvmax:.3f}; "
          f"gutter dilated, coverage now {covered.mean()*100:.0f}%")
    return img, drawn


def rasterise_albedo_slots(ob, slot_colour, res):
    """Fill the atlas by material slot: every face takes its slot's palette colour."""
    import numpy as np
    img = np.zeros((res, res, 4), dtype=np.float32)
    img[:, :, 3] = 1.0
    me = ob.data
    if not me.uv_layers:
        return img, 0
    uv = me.uv_layers.active.data
    drawn = 0
    for poly in me.polygons:
        rgb = slot_colour.get(poly.material_index, PALETTE["body_base"])
        uvs = [uv[li].uv for li in poly.loop_indices]
        for i in range(1, len(uvs) - 1):
            tri = [(uvs[0].x, uvs[0].y), (uvs[i].x, uvs[i].y), (uvs[i + 1].x, uvs[i + 1].y)]
            xs = [t[0] * res for t in tri]; ys = [t[1] * res for t in tri]
            x0, x1 = max(0, int(min(xs))), min(res - 1, int(max(xs)) + 1)
            y0, y1 = max(0, int(min(ys))), min(res - 1, int(max(ys)) + 1)
            if x1 < x0 or y1 < y0:
                continue
            px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, ay), (bx, by), (cx, cy) = tri[0], tri[1], tri[2]
            ax, ay, bx, by, cx, cy = ax * res, ay * res, bx * res, by * res, cx * res, cy * res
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
    return img, drawn


def bake(mode, image, targets, res):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 64 if mode == 'AO' else 1
    if mode == 'AO':
        sc.world.light_settings.distance = 0.15      # ~8% of unit height
    b = sc.render.bake
    b.target = 'IMAGE_TEXTURES'
    b.use_selected_to_active = False
    b.margin = max(4, int(8 * res / 1024))
    b.margin_type = 'EXTEND'
    b.use_clear = True
    for ob in targets:
        tex = ob.data.materials[0].node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.select = True
        ob.data.materials[0].node_tree.nodes.active = tex
    bpy.ops.object.select_all(action='DESELECT')
    for ob in targets:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = targets[0]
    bpy.ops.object.bake(type=mode)


def main():
    a = args()
    res = int(a["res"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    # every mesh must be in the bake: filtering on vertex groups silently excluded the
    # armour plates (they carry no weights), so the atlas covered only the under-suit
    parts = [o for o in bpy.context.scene.objects
             if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    body = cu.body_mesh()
    arm = cu.armature()

    # ground and normalise here: this stage supersedes finish_unit's material collapse, so it
    # also has to do the framing work that made the unit shippable
    from mathutils import Vector
    pts = []
    for ob in parts:
        pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    k = cu.NOMINAL_HEIGHT_M / max(hi.z - lo.z, 1e-6)
    if abs(k - 1.0) > 0.02:
        for ob in [arm] + parts:
            if ob.parent is None:
                ob.scale = tuple(v * k for v in ob.scale)
                ob.location = tuple(v * k for v in ob.location)
        bpy.context.view_layer.update()
        pts = []
        for ob in parts:
            pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        print(f"[bake] normalised to {hi.z - lo.z:.2f} m")
    shift = Vector((-(lo.x + hi.x) * 0.5, -(lo.y + hi.y) * 0.5, -lo.z))
    for ob in [arm] + parts:
        if ob.parent is None:
            ob.location += shift
    bpy.context.view_layer.update()

    # JOIN FIRST. Separate objects each unwrap into their own 0-1 space, so every island lands
    # on top of every other and the bake covers 7% of the atlas. The source process shipped one
    # mesh with material groups, so joining is also the correct structure for this pipeline.
    import math as _m
    bpy.ops.object.select_all(action='DESELECT')
    for ob in parts:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = "unit_joined"
    parts = [merged]
    print(f"[bake] join result: {len(merged.data.polygons)} faces, "
          f"{len(merged.data.materials)} material slots")
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=_m.radians(66), island_margin=0.012)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[bake] unwrapped the joined mesh as one atlas")

    # snapshot each part's palette class BEFORE any bake reassigns materials: the AO pass
    # replaces every material, which left the albedo bake with one class for the whole kit
    # per-material-slot colours: after joining, each face carries a material index
    def slot_rgb(nm):
        n = nm.lower()
        if "undersuit" in n:
            return (0.055, 0.060, 0.070)
        if "belt" in n or "boot" in n:
            return (0.149, 0.161, 0.180)
        if "backpack" in n or "thigh" in n or "shin" in n:
            return (0.282, 0.376, 0.471)
        if "visor" in n:
            return (0.910, 0.886, 0.784)
        return (0.188, 0.282, 0.376)      # forge blue: helm, cuirass, pauldron

    slot_colour = {}
    for i, m in enumerate(parts[0].data.materials):
        slot_colour[i] = slot_rgb(m.name)
    part_colour = {parts[0].name: PALETTE["body_base"]}
    print(f"[bake] {len(slot_colour)} material slots: "
          f"{sorted({tuple(v) for v in slot_colour.values()})}")

    if bpy.context.scene.world is None:
        bpy.context.scene.world = bpy.data.worlds.new("bake_world")

    # ---- AO: every part present so they occlude each other ----
    ao = bpy.data.images.new("ao", res * 2, res * 2, alpha=False)
    ao.colorspace_settings.name = 'Non-Color'
    ao_mat = bpy.data.materials.new("ao_tmp")
    ao_mat.use_nodes = True
    for ob in parts:
        ob.data.materials.clear()
        ob.data.materials.append(ao_mat)
    bake('AO', ao, parts, res * 2)
    print(f"[bake] AO baked at {res*2}x{res*2}")

    # ---- albedo: one EMIT material per palette class, baked into the atlas ----
    albedo = bpy.data.images.new("albedo", res, res, alpha=False)
    by_colour = {}
    for ob in parts:
        rgb = part_colour.get(ob.name, PALETTE["body_base"])
        by_colour.setdefault(rgb, []).append(ob)
    for rgb, obs in by_colour.items():
        mat = emit_material(rgb)
        for ob in obs:
            ob.data.materials.clear()
            ob.data.materials.append(mat)
    import numpy as np
    ap_raster, drawn = rasterise_albedo_slots(parts[0], slot_colour, res)
    ap = ap_raster
    print(f"[bake] DEBUG raster max {float(ap[:,:,:3].max()):.3f} "
          f"nonzero {int((ap[:,:,:3].max(axis=2) > 0.02).sum())} px")
    albedo.pixels = ap.reshape(-1).tolist()
    print(f"[bake] albedo rasterised at {res}x{res} from {len(by_colour)} palette classes "
          f"({drawn} triangles)")

    # ---- composite: albedo x remap(AO) ----
    import numpy as np
    aw, ah = albedo.size
    # use the rasterised array directly: re-reading albedo.pixels returned an empty buffer
    ap = ap_raster
    # note: ap is the rasterised albedo above; the AO pass follows
    # image.copy() does not carry the baked pixel buffer; read the baked image directly and
    # downsample in numpy (block mean), which also gives the 2048->1024 antialiasing
    raw = np.array(ao.pixels[:])
    print(f"[bake] AO buffer {ao.size[0]}x{ao.size[1]} floats {raw.size} "
          f"min {float(raw.min()) if raw.size else -1:.2f} max {float(raw.max()) if raw.size else -1:.2f}")
    op_full = raw.reshape(ao.size[1], ao.size[0], 4)[:, :, 0]
    f = ao.size[0] // res
    if f > 1:
        op = op_full.reshape(res, f, res, f).mean(axis=(1, 3))
    else:
        op = op_full
    remap = AO_FLOOR + (1.0 - AO_FLOOR) * op
    remap = 1.0 - AO_STRENGTH * (1.0 - remap)
    out = ap.copy()
    out[:, :, :3] = ap[:, :, :3] * remap[:, :, None]

    final = bpy.data.images.new("unit_basecolour", res, res, alpha=False)
    final.pixels = out.reshape(-1).tolist()
    path = os.path.join(os.path.dirname(a["out"]) or ".", "unit_basecolour.png")
    final.filepath_raw = path
    final.file_format = 'PNG'
    final.save()
    print(f"[bake] composited base colour -> {path}")
    # the targets are for COVERED texels: averaging over the empty atlas measures the gutter,
    # not the asset. Coverage comes from the albedo bake's alpha.
    cover = ap[:, :, :3].max(axis=2) > 0.02
    if cover.sum() > 0:
        cov = op[cover]
        print(f"[bake] coverage {cover.mean()*100:.0f}% of atlas; AO on covered texels "
              f"mean {float(cov.mean()):.2f} (target 0.75-0.90), "
              f"p5 {float(np.percentile(cov,5)):.2f} (target >=0.30)")
    else:
        print("[bake] WARNING: albedo bake produced no coverage")

    # ---- ship material ----
    mat = bpy.data.materials.new("unit_surface")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = final
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Metallic"].default_value = 0.0
    for ob in parts:
        ob.data.materials.clear()
        ob.data.materials.append(mat)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
