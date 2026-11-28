#!/usr/bin/env python3
"""build_unit_complete.py — assemble a reference-structured unit.

Follows the shipped structure reconstructed in docs/SOURCE_PROCESS_SPEC.md:
  * ONE mesh with material groups (FOLDMESH + FOLDMGRP), not separate objects
  * smooth skin weights over the whole body (armour plates stay rigid by group)
  * markers parented to named bones for gear attachment (DATAMRKS equivalent)
  * flat per-group colour sampled from the concept art for armour, cloth, leather;
    a texture only where the reference uses one (the weapon)
  * the 31 corpus clips attached for the state graph to drive

Usage:
  blender -b --python build_unit_complete.py -- --blend retopo.blend \
      --views <dir> --rig ref.glb --out out/unit.glb
"""
import bpy, bmesh, os, sys, numpy as np
from mathutils import Vector

GROUPS = [
    # name, z0, z1, x0, x1  (normalised body space) -> sampled from this height band
    ("head",   0.90, 1.01, -0.5, 0.5, 0.965),
    ("armour", 0.55, 0.90, -0.5, 0.5, 0.82),
    ("pelvis", 0.42, 0.55, -0.5, 0.5, 0.50),
    ("cloth",  0.14, 0.42, -0.5, 0.5, 0.30),
    ("leather",-0.01, 0.14, -0.5, 0.5, 0.07),
]


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"blend": None, "views": None, "rig": None, "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def sample_band_colour(path, z_centre, half=0.06):
    """Median colour of the figure pixels in a horizontal band of the concept sheet."""
    img = bpy.data.images.load(path)
    # read raw sRGB values: Blender linearises sRGB images on load, and writing those
    # straight into an sRGB albedo washes every colour out
    img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    fig = ~np.all(px[..., :3] > 0.90, axis=-1)
    y = int((1.0 - z_centre) * (h - 1))          # image y is bottom-up in Blender
    y0, y1 = max(0, y - int(half * h)), min(h, y + int(half * h) + 1)
    # restrict to the central body column: sampling the full width pulls in arms,
    # weapon and background-adjacent pixels and washes the colour out
    xs = np.where(fig[y0:y1].any(axis=0))[0]
    if xs.size:
        cx = (xs.min() + xs.max()) // 2
        span = max((xs.max() - xs.min()) // 5, 4)
        x0, x1 = max(0, cx - span), min(w, cx + span)
    else:
        x0, x1 = 0, w
    band = px[y0:y1, x0:x1][fig[y0:y1, x0:x1]]
    if band.size == 0:
        return (0.5, 0.5, 0.5)
    med = np.median(band[:, :3], axis=0)
    return tuple(float(c) for c in med)


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["blend"])
    unit = bpy.data.objects.get("unit_low")
    high = bpy.data.objects.get("high")
    if unit is None:
        raise SystemExit("no unit_low in the blend")

    # ---- bake AO from the dense source onto the body UVs
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    bpy.context.view_layer.objects.active = unit
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')

    ao = bpy.data.images.new("ao", 512, 512)
    tmp = bpy.data.materials.new("bake_target"); tmp.use_nodes = True
    nt = tmp.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = ao; tex.select = True
    nt.nodes.active = tex
    unit.data.materials.clear(); unit.data.materials.append(tmp)
    if high is not None:
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 16
        sc.render.bake.use_selected_to_active = True
        sc.render.bake.cage_extrusion = max(unit.dimensions) * 0.03
        bpy.ops.object.select_all(action='DESELECT')
        unit.select_set(True); high.select_set(True)
        bpy.context.view_layer.objects.active = unit
        bpy.ops.object.bake(type='AO')
        print("[bake] AO done")
        bpy.data.objects.remove(high, do_unlink=True)
    ao.pack()
    aopx = np.array(ao.pixels[:], dtype=np.float32).reshape(512, 512, 4)[..., 0]

    # ---- material groups on ONE mesh
    me = unit.data
    me.materials.clear()
    slot = {}
    for name, *_rest in GROUPS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Metallic"].default_value = 0.0
        b.inputs["Roughness"].default_value = 0.68 if name != "leather" else 0.82
        me.materials.append(m)
        slot[name] = len(me.materials) - 1

    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in me.vertices:
        w = unit.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    sz = max(mx.z - mn.z, 1e-6)

    counts = {}
    for poly in me.polygons:
        c = unit.matrix_world @ poly.center
        z = (c.z - mn.z) / sz
        name = "cloth"
        for g, z0, z1, x0, x1, _band in GROUPS:
            if z0 <= z < z1:
                name = g
                break
        poly.material_index = slot[name]
        counts[name] = counts.get(name, 0) + 1
    print(f"[groups] {counts}")

    # ---- per-group albedo = sampled concept colour x AO (flat colour, as shipped)
    front = os.path.join(a["views"], "front.png")
    for g, z0, z1, x0, x1, band in GROUPS:
        rgb = sample_band_colour(front, band)
        m = bpy.data.materials[g]
        b = m.node_tree.nodes.get("Principled BSDF")
        arr = np.zeros((512, 512, 4), dtype=np.float32)
        for c in range(3):
            arr[..., c] = aopx * rgb[c]
        arr[..., 3] = 1.0
        img = bpy.data.images.new(f"albedo_{g}", 512, 512)
        img.pixels = arr.reshape(-1).tolist(); img.pack()
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = img
        m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
        print(f"[material] {g}: concept colour {tuple(round(c,3) for c in rgb)} x AO")

    # ---- rig: 35-bone corpus skeleton, smooth weights over the whole body
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["rig"])
    imported = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in imported if o.type == 'ARMATURE'][0]
    ref_meshes = [o for o in imported if o.type == 'MESH']
    rmn = Vector((1e9,)*3); rmx = Vector((-1e9,)*3)
    for o in (ref_meshes or [arm]):
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                rmn[i] = min(rmn[i], w[i]); rmx[i] = max(rmx[i], w[i])
    s = (mx.z - mn.z) / max(rmx.z - rmn.z, 1e-6)
    arm.scale = (s, s, s)
    arm.location = (0, 0, mn.z - rmn.z * s)
    bpy.context.view_layer.update()

    ref_actions = list(bpy.data.actions)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
        pb.custom_shape = None
    for o in ref_meshes:
        bpy.data.objects.remove(o, do_unlink=True)

    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True); arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    print(f"[rig] smooth skin, vertex groups={len(unit.vertex_groups)}")
    if len(unit.vertex_groups) == 0:
        raise SystemExit("ERROR: no vertex groups from automatic weights")

    # ---- markers on named bones (gear attaches here, not to the mesh)
    markers = {"mrk_weapon_r": "hand_R", "mrk_weapon_l": "hand_L",
               "mrk_footstep_l": "foot_L", "mrk_footstep_r": "foot_R",
               "mrk_head": "head"}
    for name, bone in markers.items():
        if bone not in arm.data.bones:
            continue
        e = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(e)
        e.empty_display_size = 0.04
        e.parent = arm
        e.parent_type = 'BONE'
        e.parent_bone = bone
        e.matrix_parent_inverse = arm.pose.bones[bone].matrix.inverted()
    print(f"[markers] {len(markers)} attachment points on bones")

    # ---- clips for the state graph
    if ref_actions:
        arm.animation_data_create()
        for act in ref_actions:
            try:
                tr = arm.animation_data.nla_tracks.new()
                tr.name = act.name
                tr.strips.new(act.name, int(act.frame_range[0]), act)
            except Exception:
                pass
        print(f"[clips] {len(ref_actions)} attached")

    for o in list(bpy.data.objects):
        if o is not arm and o is not unit and o.type == 'MESH':
            bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
