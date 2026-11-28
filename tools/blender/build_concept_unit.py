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
    m = low.modifiers.new("dec", 'DECIMATE')
    m.decimate_type = 'COLLAPSE'
    m.ratio = a["tris"] / max(tri_count(low), 1)
    bpy.ops.object.modifier_apply(modifier=m.name)
    print(f"[2] decimated to {tri_count(low)} tris in {time.time()-t:.1f}s")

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
