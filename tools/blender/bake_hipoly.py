#!/usr/bin/env python3
"""bake_hipoly.py — bake the high-poly sculpt onto the low-poly. The 2008 method.

This is the piece that has been missing all day. A 2008 asset does not get its crisp plate
edges from geometry at 5k triangles - it gets them from a normal map baked off a high-poly
sculpt. The Relic character artist said exactly that: ZBrush high-res assets baked to normal,
cavity and occlusion maps.

We have both halves and never joined them:
  high  li_rt_final.glb  832,536 tris, 13 parts
  low   li_rt_v3.glb      10,136 tris, same 13 part names
So: unwrap the low, bake normal and colour from the high with selected-to-active, apply, and
the low-poly reads with the high-poly's surface detail.

  blender -b --python bake_hipoly.py -- --low low.glb --high high.glb --out unit.glb --res 2048
"""
import bpy, os, sys
from mathutils import Vector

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
    # join the low-poly so it unwraps into one shared atlas
    bpy.ops.object.select_all(action='DESELECT')
    for o in low:
        o.select_set(True)
    bpy.context.view_layer.objects.active = low[0]
    bpy.ops.object.join()
    lo = bpy.context.view_layer.objects.active
    lo.name = "low"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[bake] low-poly joined: {len(lo.data.polygons)} faces, unwrapped")

    before = {o.name for o in bpy.context.scene.objects}
    bpy.ops.import_scene.gltf(filepath=a["high"])
    high = [o for o in bpy.context.scene.objects
            if o.name not in before and o.type == 'MESH']
    print(f"[bake] high-poly imported: {len(high)} parts")

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 8
    if sc.world is None:
        sc.world = bpy.data.worlds.new("w")

    nrm = bpy.data.images.new("normal", res, res, alpha=False, float_buffer=True)
    nrm.colorspace_settings.name = 'Non-Color'
    col = bpy.data.images.new("colour", res, res, alpha=False)
    ao = bpy.data.images.new("ao", res, res, alpha=False)
    ao.colorspace_settings.name = 'Non-Color'

    mat = bpy.data.materials.new("bake_target")
    mat.use_nodes = True
    lo.data.materials.clear()
    lo.data.materials.append(mat)
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = nrm
    nt.nodes.active = tex
    tex.select = True

    b = sc.render.bake
    b.use_selected_to_active = True
    # A 10k decimation of an 832k sculpt deviates by more than 3 cm in places, so the default
    # cage misses and leaves black holes. Widen until the rays connect.
    b.cage_extrusion = 0.12
    b.max_ray_distance = 0.30
    b.margin = 16
    b.margin_type = 'EXTEND'
    b.use_clear = True
    b.normal_space = 'TANGENT'

    def bake_to(img, kind, samples=8):
        tex.image = img
        nt.nodes.active = tex
        sc.cycles.samples = samples
        bpy.ops.object.select_all(action='DESELECT')
        for o in high:
            o.select_set(True)
        lo.select_set(True)
        bpy.context.view_layer.objects.active = lo
        bpy.ops.object.bake(type=kind)
        print(f"[bake] {kind} -> {img.name} {img.size[0]}x{img.size[1]}")

    # smooth shading on the low-poly: flat faces plus a normal map reads as faceting
    for poly in lo.data.polygons:
        poly.use_smooth = True

    bake_to(nrm, 'NORMAL', 8)
    bake_to(ao, 'AO', 64)
    # colour only: a DIFFUSE bake with direct/indirect on captures lighting, not albedo,
    # which is why the first attempt came out dark
    b.use_pass_direct = False
    b.use_pass_indirect = False
    b.use_pass_color = True
    bake_to(col, 'DIFFUSE', 8)

    # ship: colour + normal, so the low-poly reads with the sculpt's surface
    bsdf = nt.nodes["Principled BSDF"]
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE':
            nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = col
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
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
