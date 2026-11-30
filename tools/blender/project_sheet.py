#!/usr/bin/env python3
"""project_sheet.py — multi-view camera projection of the concept sheet onto the model.

The single projection we had covered only part of the surface and left black holes, which then
baked straight through to the low-poly. The documented approach for this is not one projection:
project each view onto the faces that face it, and blend where they meet.

This projects the sheet's four views onto the corresponding sides of the model, mapping each
view's faces into that view's rectangle on the sheet, then bakes the sheet itself as emission.
Result is one colour map covering the whole surface.

  blender -b --python project_sheet.py -- --model high.glb --sheet sheet.jpg --out coloured.glb
"""
import bpy, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# view -> (rect x, y, w, h on the sheet, camera direction)
VIEWS = {
    "front": ((92, 182, 228, 654), (0, -1, 0)),
    "left":  ((500, 183, 239, 646), (-1, 0, 0)),
    "back":  ((922, 183, 116, 645), (0, 1, 0)),
    "right": ((1212, 188, 269, 641), (1, 0, 0)),
}
SHEET_W, SHEET_H = 1600, 900


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"model": None, "sheet": None, "out": "/tmp/coloured.glb", "res": "2048"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    res = int(a["res"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["model"])
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and not o.name.startswith("Icosphere")]
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if arm:
        arm[0].data.pose_position = 'REST'

    # a fresh UV layer for the projection
    for ob in meshes:
        while ob.data.uv_layers:
            ob.data.uv_layers.remove(ob.data.uv_layers[0])
        ob.data.uv_layers.new(name="projected")

    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) * 0.5
    size = max(hi.z - lo.z, hi.x - lo.x, hi.y - lo.y)

    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("proj")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = size * 1.02
    cam = bpy.data.objects.new("proj", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    img = bpy.data.images.load(a["sheet"])

    for view, (rect, direction) in VIEWS.items():
        d = Vector(direction).normalized()
        cam.location = ctr - d * size * 3
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.view_layer.update()

        x, y, w, h = rect
        # the sheet's rect in UV space, flipped in V because images are top-left origin
        u0 = x / SHEET_W
        u1 = (x + w) / SHEET_W
        v1 = 1.0 - (y / SHEET_H)
        v0 = 1.0 - ((y + h) / SHEET_H)

        # uv.project_from_view needs a 3D viewport, which background mode does not have.
        # Project the vertices analytically onto the view plane instead - same result, and it
        # runs headless.
        right = d.cross(Vector((0, 0, 1)))
        if right.length < 1e-6:
            right = d.cross(Vector((1, 0, 0)))
        right.normalize()
        up = right.cross(d).normalized()

        for ob in meshes:
            mw = ob.matrix_world
            uvl = ob.data.uv_layers.active.data
            for poly in ob.data.polygons:
                n = (mw.to_3x3() @ poly.normal).normalized()
                if n.dot(d) <= 0.30:
                    continue
                for li in poly.loop_indices:
                    vi = ob.data.loops[li].vertex_index
                    p = mw @ ob.data.vertices[vi].co
                    rel = p - ctr
                    u = (rel.dot(right) / size) + 0.5
                    v = (rel.dot(up) / size) + 0.5
                    uvl[li].uv = (u0 + max(0.0, min(1.0, u)) * (u1 - u0),
                                  v0 + max(0.0, min(1.0, v)) * (v1 - v0))
        print(f"[proj] {view}: rect {rect} projected")

    # bake the sheet through the projected UVs
    mat = bpy.data.materials.new("sheet")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    for ob in meshes:
        ob.data.materials.clear()
        ob.data.materials.append(mat)

    out_img = bpy.data.images.new("colour", res, res, alpha=False)
    tex.image = out_img
    nt.nodes.active = tex
    tex.select = True
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 4
    b = sc.render.bake
    b.use_selected_to_active = False
    b.margin = 16
    b.margin_type = 'EXTEND'
    b.use_clear = True
    bpy.ops.object.select_all(action='DESELECT')
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.bake(type='EMIT')
    print("[proj] sheet baked into the projected UVs")

    path = os.path.join(os.path.dirname(a["out"]) or ".", "sheet_projected.png")
    out_img.filepath_raw = path
    out_img.file_format = 'PNG'
    out_img.save()

    bsdf_mat = bpy.data.materials.new("final")
    bsdf_mat.use_nodes = True
    b2 = bsdf_mat.node_tree.nodes["Principled BSDF"]
    t2 = bsdf_mat.node_tree.nodes.new("ShaderNodeTexImage"); t2.image = out_img
    bsdf_mat.node_tree.links.new(t2.outputs["Color"], b2.inputs["Base Color"])
    b2.inputs["Roughness"].default_value = 0.62
    for ob in meshes:
        ob.data.materials.clear()
        ob.data.materials.append(bsdf_mat)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
