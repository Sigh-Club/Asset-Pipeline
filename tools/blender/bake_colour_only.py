#!/usr/bin/env python3
"""bake_colour_only.py — the smallest possible high-to-low colour bake, to isolate the fault.

Bakes only the high-poly's albedo onto the low-poly's UVs, writes it to disk, and assigns it
as base colour. No normal map, no AO, one image. If the render shows the concept texture, the
transfer works and the earlier black/white patchwork was an image-reference mistake.

  blender -b --python bake_colour_only.py -- --low low.glb --high high.glb --out unit.glb
"""
import bpy, os, sys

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
    # WELD FIRST: the reconstruction is unwelded, so every triangle is its own island and the
    # atlas becomes a scatter of specks - each face then samples a random dot, which is the
    # black/white patchwork. Welding gives contiguous surfaces and real UV islands.
    import bmesh
    bm = bmesh.new(); bm.from_mesh(lo.data)
    before_v = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(lo.data); bm.free()
    print(f"[bake] welded low-poly {before_v} -> {len(lo.data.vertices)} verts")
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    for p in lo.data.polygons:
        p.use_smooth = True

    before = {o.name for o in bpy.context.scene.objects}
    bpy.ops.import_scene.gltf(filepath=a["high"])
    high = [o for o in bpy.context.scene.objects
            if o.name not in before and o.type == 'MESH']

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 8
    if sc.world is None:
        sc.world = bpy.data.worlds.new("w")

    img = bpy.data.images.new("colour", res, res, alpha=False)
    mat = bpy.data.materials.new("target")
    mat.use_nodes = True
    lo.data.materials.clear()
    lo.data.materials.append(mat)
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.nodes.active = tex
    tex.select = True

    b = sc.render.bake
    b.use_selected_to_active = True
    b.cage_extrusion = 0.12
    b.max_ray_distance = 0.30
    b.margin = 16
    b.margin_type = 'EXTEND'
    b.use_clear = True
    b.use_pass_direct = False
    b.use_pass_indirect = False
    b.use_pass_color = True

    bpy.ops.object.select_all(action='DESELECT')
    for o in high:
        o.select_set(True)
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    # The high-poly's concept_atlas is present in the material but NOT linked to Base Color -
    # its albedo is a flat 0.8 grey, which is what a DIFFUSE bake captured. Drive each image
    # through Emission and bake EMIT so the actual texture colours transfer.
    for o in high:
        for m in o.data.materials:
            if not m or not m.use_nodes:
                continue
            nt2 = m.node_tree
            img_node = next((n for n in nt2.nodes if n.type == 'TEX_IMAGE' and n.image), None)
            if img_node is None:
                continue
            em = nt2.nodes.new("ShaderNodeEmission")
            nt2.links.new(img_node.outputs["Color"], em.inputs["Color"])
            out = next((n for n in nt2.nodes if n.type == 'OUTPUT_MATERIAL'), None)
            if out:
                nt2.links.new(em.outputs["Emission"], out.inputs["Surface"])
    bpy.ops.object.bake(type='EMIT')

    path = os.path.join(os.path.dirname(a["out"]) or ".", "colour_bake.png")
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    print(f"[bake] colour written to {path}")

    bsdf = nt.nodes["Principled BSDF"]
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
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
