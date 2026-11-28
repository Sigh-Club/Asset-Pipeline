#!/usr/bin/env python3
"""build_concept_unit.py — dense generated mesh -> game-ready textured unit.

Route (the one the reference games used):
  dense source (Hunyuan/TRELLIS output)
    -> decimate to the measured DoW2 budget (shape is preserved, unlike voxel remesh)
    -> UV unwrap
    -> bake AO and normal from the dense source onto the low mesh
    -> team-colour albedo x AO, normal map applied
    -> export GLB

Usage:
  blender -b --python build_concept_unit.py -- --src dense.glb --out out/unit \
      [--tris 4000] [--tex 512]
"""
import bpy, os, sys, time
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"src": None, "out": "/tmp/concept_unit", "tris": 4000, "tex": 512}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["tris"] = int(a["tris"]); a["tex"] = int(a["tex"])
    return a


def join_meshes(name):
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    return ob


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["src"])
    high = join_meshes("high")
    print(f"[1] source tris={tri_count(high)}")

    # low: duplicate then decimate to budget
    bpy.ops.object.select_all(action='DESELECT')
    high.select_set(True)
    bpy.context.view_layer.objects.active = high
    bpy.ops.object.duplicate()
    low = bpy.context.view_layer.objects.active
    low.name = "unit_low"
    t = time.time()
    # planar dissolve first: merges coplanar faces and KEEPS hard-surface edges,
    # which a pure collapse destroys (that is what melts armour into a blob)
    m = low.modifiers.new("planar", 'DECIMATE')
    m.decimate_type = 'DISSOLVE'
    m.angle_limit = 0.09          # ~5 degrees
    m.delimit = {'MATERIAL', 'SEAM'}
    bpy.ops.object.modifier_apply(modifier=m.name)
    planar_tris = tri_count(low)
    m = low.modifiers.new("dec", 'DECIMATE')
    m.decimate_type = 'COLLAPSE'
    m.ratio = min(1.0, a["tris"] / max(planar_tris, 1))
    bpy.ops.object.modifier_apply(modifier=m.name)
    print(f"[2] planar={planar_tris} -> {tri_count(low)} tris in {time.time()-t:.1f}s")

    # UV unwrap the low
    bpy.ops.object.select_all(action='DESELECT')
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.006)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[3] unwrapped, uv layers={[u.name for u in low.data.uv_layers]}")

    # bake targets
    tex = a["tex"]
    ao = bpy.data.images.new("ao", tex, tex)
    nrm = bpy.data.images.new("normal", tex, tex, alpha=False)
    nrm.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new("unit_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    base = nt.nodes.new("ShaderNodeRGB"); base.outputs[0].default_value = (0.42, 0.16, 0.12, 1)
    aotex = nt.nodes.new("ShaderNodeTexImage"); aotex.image = ao
    mix = nt.nodes.new("ShaderNodeMixRGB"); mix.blend_type = 'MULTIPLY'; mix.inputs[0].default_value = 1.0
    nt.links.new(base.outputs[0], mix.inputs[1])
    nt.links.new(aotex.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    ntex = nt.nodes.new("ShaderNodeTexImage"); ntex.image = nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(ntex.outputs[0], nmap.inputs["Color"])
    nt.links.new(nmap.outputs[0], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.6
    low.data.materials.clear()
    low.data.materials.append(mat)

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 16
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = max(low.dimensions) * 0.03
    sc.render.bake.margin = 4

    def bake(kind, image):
        for n in nt.nodes:
            n.select = False
        ntex_node = aotex if image is ao else ntex
        ntex_node.select = True
        nt.nodes.active = ntex_node
        bpy.ops.object.select_all(action='DESELECT')
        low.select_set(True)
        high.select_set(True)
        bpy.context.view_layer.objects.active = low
        t0 = time.time()
        bpy.ops.object.bake(type=kind)
        print(f"[bake] {kind} {tex}px {time.time()-t0:.1f}s")

    bake('AO', ao)
    bake('NORMAL', nrm)

    # ---- material zones -------------------------------------------------
    # DoW2 units are not one colour: armour takes the faction colour, boots are
    # leather, cloth is dark, the weapon is near-black metal and trim is brass.
    # Zone the mesh by region and give each zone its own colour/roughness/metal.
    import numpy as np
    ZONES = [
        ("armour",  (0.46, 0.45, 0.43), 0.50, 0.25),   # faction plate, painted metal
        ("cloth",   (0.13, 0.12, 0.11), 0.90, 0.00),
        ("leather", (0.20, 0.13, 0.08), 0.80, 0.00),
        ("weapon",  (0.05, 0.05, 0.06), 0.35, 0.90),
        ("trim",    (0.62, 0.47, 0.18), 0.35, 0.90),
        ("visor",   (0.03, 0.04, 0.05), 0.15, 0.60),
    ]

    # classify in NORMALISED space: the generated mesh has no fixed scale/origin
    from mathutils import Vector as _V
    bmin = _V((1e9,)*3); bmax = _V((-1e9,)*3)
    for v in low.data.vertices:
        wv = low.matrix_world @ v.co
        for i in range(3):
            bmin[i] = min(bmin[i], wv[i]); bmax[i] = max(bmax[i], wv[i])
    height = max(bmax.z - bmin.z, 1e-6)
    width = max(bmax.x - bmin.x, 1e-6)
    depth = max(bmax.y - bmin.y, 1e-6)
    print(f"[zones] bbox height={height:.3f} width={width:.3f} depth={depth:.3f}")

    def zone_of(c):
        x = (c[0] - bmin.x) / width - 0.5     # -0.5..0.5
        y = (c[1] - bmin.y) / depth           # 0..1 (front is low)
        z = (c[2] - bmin.z) / height          # 0..1 feet..head
        if z > 0.93 and y < 0.55:         return 5   # visor slit at the front of the helmet
        if z > 0.74 and abs(x) > 0.20:    return 0   # pauldrons
        if z > 0.55:                      return 0   # helmet + chest plate
        if 0.30 < z < 0.66 and y < 0.34:  return 3   # rifle held across the body
        if z < 0.14:                      return 2   # boots
        if abs(x) > 0.16:                 return 1   # arms / cloth
        return 1

    me = low.data
    me.materials.clear()
    mats = []
    for name, rgb, rough, metal in ZONES:
        m = bpy.data.materials.new(f"zone_{name}")
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        b.inputs["Base Color"].default_value = (*rgb, 1)
        me.materials.append(m)
        mats.append(m)

    counts = {}
    for poly in me.polygons:
        c = poly.center
        zi = zone_of((c.x, c.y, c.z))
        poly.material_index = zi
        counts[ZONES[zi][0]] = counts.get(ZONES[zi][0], 0) + 1
    print(f"[zones] {counts}")

    # per-zone albedo = zone colour x baked AO, wired directly for glTF export
    w, h = ao.size
    aoarr = np.array(ao.pixels[:]).reshape(h, w, 4)
    for name, rgb, rough, metal in ZONES:
        m = bpy.data.materials[f"zone_{name}"]
        nt2 = m.node_tree
        b2 = nt2.nodes.get("Principled BSDF")
        img = bpy.data.images.new(f"albedo_{name}", w, h)
        arr = np.empty_like(aoarr)
        for c_ in range(3):
            arr[..., c_] = aoarr[..., 0] * rgb[c_]
        arr[..., 3] = 1.0
        img.pixels = arr.reshape(-1).tolist()
        img.pack()
        tex2 = nt2.nodes.new("ShaderNodeTexImage"); tex2.image = img
        nt2.links.new(tex2.outputs[0], b2.inputs["Base Color"])
        ntex2 = nt2.nodes.new("ShaderNodeTexImage"); ntex2.image = nrm
        nmap2 = nt2.nodes.new("ShaderNodeNormalMap")
        nt2.links.new(ntex2.outputs[0], nmap2.inputs["Color"])
        nt2.links.new(nmap2.outputs[0], b2.inputs["Normal"])

    # compose albedo * AO into one image and wire it directly: the glTF exporter only
    # carries recognised node patterns, not MixRGB chains
    import numpy as np
    w, h = ao.size
    aoarr = np.array(ao.pixels[:]).reshape(h, w, 4)   # do not shadow the args dict
    base_rgb = np.array([0.42, 0.16, 0.12, 1.0])
    alb = np.empty_like(aoarr)
    for c in range(3):
        alb[..., c] = aoarr[..., 0] * base_rgb[c]
    alb[..., 3] = 1.0
    albimg = bpy.data.images.new("albedo", w, h)
    albimg.pixels = alb.reshape(-1).tolist()
    albimg.pack()
    atex = nt.nodes.new("ShaderNodeTexImage"); atex.image = albimg
    nt.links.new(atex.outputs[0], bsdf.inputs["Base Color"])
    for img in (ao, nrm):
        path = os.path.join(os.path.dirname(a["out"]) or ".", f"{os.path.basename(a['out'])}_{img.name}.png")
        img.filepath_raw = path
        img.file_format = 'PNG'
        img.save()
        print(f"[save] {path}")

    for img in (ao, nrm):
        img.pack()
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a["out"] + ".blend")
    print("[ok] saved", a["out"] + ".blend")


if __name__ == "__main__":
    main()
