#!/usr/bin/env python3
"""bake_full.py — colour AND normal from the high-poly sculpt onto the low-poly.

The visual gap is surface: our low-poly is soft because it carries no normal detail. A 2008
asset gets its plate edges, panel breaks and bevels from a normal map baked off a high-poly
sculpt. That is the documented method and the one thing never applied.

  blender -b --python bake_full.py -- --low low.glb --high high.glb --out unit.glb
"""
import bpy, bmesh, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"low": None, "high": None, "out": "/tmp/unit.glb", "res": "2048"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    res = int(a["res"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["low"])
    low = [o for o in bpy.context.scene.objects
           if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    bpy.ops.object.select_all(action='DESELECT')
    for o in low:
        o.select_set(True)
    bpy.context.view_layer.objects.active = low[0]
    bpy.ops.object.join()
    lo = bpy.context.view_layer.objects.active

    # WELD: unwelded geometry makes every triangle its own UV island
    bm = bmesh.new(); bm.from_mesh(lo.data)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(lo.data); bm.free()
    print(f"[bake] welded {n0} -> {len(lo.data.vertices)} verts")

    # KEEP the inherited UVs. The high-poly carries a proper concept atlas layout and
    # decimation preserves it; smart_project was throwing that away and fragmenting the mesh
    # into hundreds of tiny islands, which is what made per-texel painting mottled.
    # The inherited atlas covers only part of the surface, and smart_project fragments the
    # mesh into hundreds of tiny islands. A lightmap pack is the tool built for bake targets:
    # full coverage, non-overlapping, with real margins.
    while lo.data.uv_layers:
        lo.data.uv_layers.remove(lo.data.uv_layers[0])
    lo.data.uv_layers.new(name="lightmap")
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    # smart_project gives a few large islands; lightmap_pack gives one island PER FACE, which
    # fragments the colour into a camouflage. For a colour atlas smart_project is correct.
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[bake] unwrapped: {len(lo.data.uv_layers[0].data)} loops")
    for p in lo.data.polygons:
        p.use_smooth = True

    before = {o.name for o in bpy.context.scene.objects}
    bpy.ops.import_scene.gltf(filepath=a["high"])
    high = [o for o in bpy.context.scene.objects
            if o.name not in before and o.type == 'MESH']

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    if sc.world is None:
        sc.world = bpy.data.worlds.new("w")

    mat = bpy.data.materials.new("t")
    mat.use_nodes = True
    nt = mat.node_tree
    lo.data.materials.clear()
    lo.data.materials.append(mat)
    tex = nt.nodes.new("ShaderNodeTexImage")
    nt.nodes.active = tex
    tex.select = True

    b = sc.render.bake
    b.use_selected_to_active = True
    b.cage_extrusion = 0.12
    b.max_ray_distance = 0.30
    b.margin = 16
    b.margin_type = 'EXTEND'
    b.use_clear = True

    def run(img, kind, samples):
        tex.image = img
        nt.nodes.active = tex
        sc.cycles.samples = samples
        bpy.ops.object.select_all(action='DESELECT')
        for o in high:
            o.select_set(True)
        lo.select_set(True)
        bpy.context.view_layer.objects.active = lo
        bpy.ops.object.bake(type=kind)
        print(f"[bake] {kind} -> {img.name}")

    # NORMAL: the surface detail, tangent space, float, non-colour
    nrm = bpy.data.images.new("normal", res, res, alpha=False, float_buffer=True)
    nrm.colorspace_settings.name = 'Non-Color'
    b.normal_space = 'TANGENT'
    run(nrm, 'NORMAL', 8)

    # COLOUR: drive the high-poly's atlas through emission so its real colours transfer
    for o in high:
        for m in o.data.materials:
            if not m or not m.use_nodes:
                continue
            img_node = next((n for n in m.node_tree.nodes
                             if n.type == 'TEX_IMAGE' and n.image), None)
            if img_node is None:
                continue
            em = m.node_tree.nodes.new("ShaderNodeEmission")
            m.node_tree.links.new(img_node.outputs["Color"], em.inputs["Color"])
            outn = next((n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL'), None)
            if outn:
                m.node_tree.links.new(em.outputs["Emission"], outn.inputs["Surface"])
    col = bpy.data.images.new("colour", res, res, alpha=False)
    run(col, 'EMIT', 4)

    for img, nm in ((nrm, "normal_bake.png"), (col, "colour_bake.png")):
        img.filepath_raw = os.path.join(os.path.dirname(a["out"]) or ".", nm)
        img.file_format = 'PNG'
        img.save()

    # ship: colour + normal, so the low-poly reads with the sculpt's surface
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE':
            nt.nodes.remove(n)
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = col
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.uv_map = lo.data.uv_layers.active.name
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.62
    for o in high:
        bpy.data.objects.remove(o, do_unlink=True)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
