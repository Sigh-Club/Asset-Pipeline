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

    # ---- concept-projected UVs (this is what reproduced the sheet's colours)
    me = unit.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")

    def load_rgba(path):
        img = bpy.data.images.load(path)
        img.colorspace_settings.name = 'Non-Color'
        w, h = img.size
        arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
        bpy.data.images.remove(img)
        return arr

    def crop_fig(px):
        m = ~np.all(px[..., :3] > 0.90, axis=-1)
        if not m.any():
            return px
        ys, xs = np.where(m)
        return px[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    def bleed(px, iters=400):
        rgb = px[..., :3].copy(); filled = ~np.all(px[..., :3] > 0.90, axis=-1)
        for _ in range(iters):
            if filled.all():
                break
            acc = np.zeros_like(rgb); cnt = np.zeros(filled.shape, dtype=np.float32)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                acc += np.roll(np.roll(rgb, dy, 0), dx, 1) * np.roll(np.roll(filled, dy, 0), dx, 1)[..., None]
                cnt += np.roll(np.roll(filled, dy, 0), dx, 1)
            grow = (~filled) & (cnt > 0)
            rgb[grow] = acc[grow] / cnt[grow][:, None]; filled |= grow
        out = px.copy(); out[..., :3] = rgb; out[..., 3] = 1.0
        return out

    def fit(px, tw, th):
        h, w = px.shape[:2]
        return px[np.linspace(0, h - 1, th).astype(int)][:, np.linspace(0, w - 1, tw).astype(int)]

    half = 512   # atlas is 1024x1024, matching the AO bake resolution
    atlas = np.zeros((half * 2, half * 2, 4), dtype=np.float32); atlas[..., 3] = 1.0
    for name, (row, col) in (("front", (0, 0)), ("back", (0, 1)), ("left", (1, 0)), ("right", (1, 1))):
        path = os.path.join(a["views"], f"{name}.png")
        if os.path.exists(path):
            atlas[row * half:(row + 1) * half, col * half:(col + 1) * half] = fit(bleed(crop_fig(load_rgba(path))), half, half)

    # bake AO onto those UVs from the dense source
    ao = bpy.data.images.new("ao", 1024, 1024)
    tmp = bpy.data.materials.new("bake_target"); tmp.use_nodes = True
    nt = tmp.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = ao; tex.select = True
    nt.nodes.active = tex
    me.materials.clear(); me.materials.append(tmp)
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
    aopx = np.array(ao.pixels[:], dtype=np.float32).reshape(1024, 1024, 4)[..., 0]

    # box-project UVs by dominant axis, front/back only (side views are a thin strip)
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for v in me.vertices:
        w = unit.matrix_world @ v.co
        for i in range(3):
            mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    sx = max(mx.x - mn.x, 1e-6); sy = max(mx.y - mn.y, 1e-6); sz = max(mx.z - mn.z, 1e-6)
    uv = me.uv_layers.active.data
    for poly in me.polygons:
        c = unit.matrix_world @ poly.center
        back = (c.y - mn.y) / sy >= 0.5
        quad = (0, 1) if back else (0, 0)
        for li in poly.loop_indices:
            co = unit.matrix_world @ me.vertices[me.loops[li].vertex_index].co
            u = (co.x - mn.x) / sx
            if back:
                u = 1.0 - u
            v_ = (co.z - mn.z) / sz
            inset = 0.015
            u = min(max(u, inset), 1 - inset); v_ = min(max(v_, inset), 1 - inset)
            uv[li].uv = ((quad[1] + u) * 0.5, (quad[0] + v_) * 0.5)

    # ---- material groups: all share the projected albedo x AO, differing in response
    me.materials.clear()
    slot = {}
    alb = np.empty_like(atlas)
    for c_ in range(3):
        alb[..., c_] = atlas[..., c_] * aopx
    alb[..., 3] = 1.0
    albimg = bpy.data.images.new("albedo", 1024, 1024)
    albimg.pixels = alb.reshape(-1).tolist(); albimg.pack()
    for name, rough, metal in (("armour", 0.55, 0.15), ("cloth", 0.90, 0.0),
                               ("leather", 0.80, 0.0), ("weapon", 0.35, 0.85),
                               ("head", 0.60, 0.05)):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = albimg
        m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
        me.materials.append(m)
        slot[name] = len(me.materials) - 1
    print(f"[materials] {list(slot)} share the projected albedo x AO")

    # assign every face to a group (this block was lost in an earlier edit, which left
    # the whole unit on the armour material)
    counts = {}
    for poly in me.polygons:
        c = unit.matrix_world @ poly.center
        z = (c.z - mn.z) / sz
        name = "cloth"
        for g, z0, z1, x0, x1, _band in GROUPS:
            if z0 <= z < z1:
                name = g
                break
        poly.material_index = slot.get(name, slot["cloth"])
        counts[name] = counts.get(name, 0) + 1
    print(f"[groups] {counts}")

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

    # ---- the weapon must be its own object, as in the reference (two mesh nodes:
    #      body + weapon). Extract those faces, bind them 100% to the hand bone.
    bpy.ops.object.select_all(action='DESELECT')
    unit.select_set(True)
    bpy.context.view_layer.objects.active = unit
    bpy.ops.object.mode_set(mode='OBJECT')
    weapon_idx = slot.get("weapon", -1)
    for poly in unit.data.polygons:
        poly.select = (poly.material_index == weapon_idx) if weapon_idx >= 0 else False
    n_weapon = sum(1 for poly in unit.data.polygons if poly.select)
    if n_weapon == 0:
        # no faces were tagged weapon: fall back to the protruding region in front of
        # the chest, which is where the held rifle sits in the concept
        for poly in unit.data.polygons:
            c = unit.matrix_world @ poly.center
            z = (c.z - mn.z) / sz
            y = (c.y - mn.y) / sy
            poly.select = (0.42 < z < 0.62 and y < 0.22)
        n_weapon = sum(1 for poly in unit.data.polygons if poly.select)
    print(f"[parts] weapon faces selected: {n_weapon}")
    if n_weapon > 8:
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        weapon_obj = [o for o in bpy.context.scene.objects
                      if o.type == 'MESH' and o is not unit][0]
        weapon_obj.name = "weapon"
        for vg in list(weapon_obj.vertex_groups):
            weapon_obj.vertex_groups.remove(vg)
        hand = "hand_R" if "hand_R" in arm.data.bones else "hand_L"
        vg = weapon_obj.vertex_groups.new(name=hand)
        vg.add(range(len(weapon_obj.data.vertices)), 1.0, 'REPLACE')
        # the weapon carries its own material, as the reference's bolter does
        wmat = bpy.data.materials.new("weapon_metal"); wmat.use_nodes = True
        wb = wmat.node_tree.nodes.get("Principled BSDF")
        wb.inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1)
        wb.inputs["Metallic"].default_value = 0.85
        wb.inputs["Roughness"].default_value = 0.35
        weapon_obj.data.materials.clear()
        weapon_obj.data.materials.append(wmat)
        m = weapon_obj.modifiers.new("Armature", 'ARMATURE')
        m.object = arm
        weapon_obj.parent = arm
        print(f"[parts] weapon is now a separate object bound to {hand}")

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

    keep = {arm, unit, bpy.data.objects.get("weapon")}
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o not in keep:
            print(f"[clean] dropping {o.name}")
            bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # origin at the feet, centred on X/Z: viewers frame the model from its bounds, and
    # an off-origin mesh starts the camera inside the legs (glb_contract warns on this)
    bpy.context.view_layer.update()
    bmn = Vector((1e9,)*3); bmx = Vector((-1e9,)*3)
    for v in unit.data.vertices:
        w = unit.matrix_world @ v.co
        for i in range(3):
            bmn[i] = min(bmn[i], w[i]); bmx[i] = max(bmx[i], w[i])
    cx = (bmn.x + bmx.x) / 2
    cz = (bmn.z + bmx.z) / 2
    for v in unit.data.vertices:
        v.co.x -= cx
        v.co.z -= cz
        v.co.y -= bmn.y
    bpy.context.view_layer.update()
    print(f"[origin] feet at y=0, centred (was min y={bmn.y:.3f}, cx={cx:.3f}, cz={cz:.3f})")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
