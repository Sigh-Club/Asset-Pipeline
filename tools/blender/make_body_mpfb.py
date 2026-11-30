#!/usr/bin/env python3
"""make_body_mpfb.py — build the body on MPFB's authored skin, not a heat solve.

Why this exists: the first body path decimated the MPFB mesh and re-bound it with envelopes,
which left 64% of vertices on a neutral bone and zero weight on the legs. The second path
voxel-remeshed it and used a heat solve, which works but destroys the edge loops at joints -
and weight quality depends on those loops.

MPFB ships a game-engine rig with authored weights: 53 bones, every one of 19,158 vertices
weighted, a joint per finger. `create_human()` alone does NOT give this - it returns an
unrigged mesh whose vertex groups are region masks (body, Left, Right, ears). The rig is a
separate call, and the identifier is `game_engine`, not `default_rig`.

So: create the human, add the game-engine rig, remap its authored groups onto our bone names,
drop MPFB's armature, decimate with the weights carried through, and bind to ours.

  blender -b --python make_body_mpfb.py -- --rig rig.glb --out body.glb [--tris 5000]
"""
import bpy, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# MPFB game-engine rig bone -> our bone. Fingers collapse into the hand.
MAP = {
    "pelvis": "pelvis",
    "spine_01": "spine_01", "spine_02": "spine_02", "spine_03": "chest",
    "neck_01": "neck", "head": "head",
}
SIDE = {
    "clavicle": "clavicle_{S}", "upperarm": "upperarm_{S}", "lowerarm": "lowerarm_{S}",
    "hand": "hand_{S}", "thigh": "thigh_{S}", "calf": "shin_{S}",
    "foot": "foot_{S}", "ball": "toe_{S}",
}
FINGERS = ("index_", "middle_", "pinky_", "ring_", "thumb_")


def target_bone(name):
    if name in MAP:
        return MAP[name]
    if name == "Root":
        return None
    for side, S in (("_l", "L"), ("_r", "R")):
        if name.endswith(side):
            base = name[:-2]
            if base in SIDE:
                return SIDE[base].format(S=S)
            if base.startswith(FINGERS):
                return f"hand_{S}"
    return None


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"rig": None, "out": "/tmp/body.glb", "tris": "5000"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mpfb')
    from bl_ext.user_default.mpfb.services.humanservice import HumanService

    human = HumanService.create_human()
    HumanService.add_builtin_rig(human, 'game_engine')
    mpfb_arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]
    src_weighted = sum(1 for v in human.data.vertices
                       if any(g.weight > 0.01 for g in v.groups))
    print(f"[mpfb] rigged source: {len(human.data.vertices)} verts, "
          f"{len(mpfb_arm.data.bones)} bones, {src_weighted} weighted")

    # remap the authored weights onto our bone names, summing where several collapse
    idx_to_name = {vg.index: vg.name for vg in human.vertex_groups}
    acc = {}
    unmapped = {}
    for v in human.data.vertices:
        for g in v.groups:
            src = idx_to_name.get(g.group, "")
            bone = target_bone(src)
            if bone is None:
                if g.weight > 0.05:
                    unmapped[src] = unmapped.get(src, 0) + 1
                continue
            if g.weight > 0.001:
                acc.setdefault(bone, []).append((v.index, g.weight))
    for vg in list(human.vertex_groups):
        human.vertex_groups.remove(vg)
    for bone, entries in acc.items():
        vg = human.vertex_groups.new(name=bone)
        for vi, w in entries:
            vg.add([vi], w, 'ADD')
    print(f"[mpfb] remapped to {len(acc)} bones")
    if unmapped:
        print(f"[mpfb] unmapped source groups carrying weight: "
              f"{sorted(unmapped.items(), key=lambda kv: -kv[1])[:6]}")

    # normalise to the unit spec BEFORE binding: MPFB's rigged human is not 1.80 m, and a
    # scale mismatch between mesh and skeleton deforms badly (measured: 2.18 m body against
    # a rig fitted for 1.80 m produced 22x stretch under the arms-raised pose).
    from mathutils import Vector
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    h = max(p.z for p in pts) - min(p.z for p in pts)
    k = 1.80 / h if h > 1e-6 else 1.0
    human.scale = (k, k, k)
    bpy.context.view_layer.update()
    pts = [human.matrix_world @ Vector(c) for c in human.bound_box]
    dz = -min(p.z for p in pts)
    human.location.z += dz
    bpy.ops.object.select_all(action='DESELECT')
    human.select_set(True)
    bpy.context.view_layer.objects.active = human
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    print(f"[mpfb] normalised from {h:.2f} m to 1.80 m, feet at z=0")

    # MPFB's own armature is no longer needed; ours drives the mesh
    bpy.data.objects.remove(mpfb_arm, do_unlink=True)
    if human.data.shape_keys:
        human.shape_key_clear()

    target = int(a["tris"])
    cur = sum(len(p.vertices) - 2 for p in human.data.polygons)
    dec = human.modifiers.new("dec", 'DECIMATE')
    dec.decimate_type = 'COLLAPSE'
    dec.ratio = min(1.0, target / max(1, cur))
    bpy.context.view_layer.objects.active = human
    bpy.ops.object.modifier_apply(modifier=dec.name)
    tris = sum(len(p.vertices) - 2 for p in human.data.polygons)
    got = sum(1 for v in human.data.vertices if any(g.weight > 0.01 for g in v.groups))
    print(f"[mpfb] decimated to {tris} tris; {got}/{len(human.data.vertices)} still weighted")

    bpy.ops.object.select_all(action='DESELECT')
    human.select_set(True)
    bpy.context.view_layer.objects.active = human
    bpy.ops.object.vertex_group_limit_total(limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    got = sum(1 for v in human.data.vertices if any(g.weight > 0.01 for g in v.groups))
    print(f"[mpfb] after 4-influence cap: {got}/{len(human.data.vertices)} weighted")

    if a["rig"]:
        bpy.ops.import_scene.gltf(filepath=a["rig"])
        arm = cu.armature()
        bones = {b.name for b in arm.data.bones}
        dropped = [vg.name for vg in human.vertex_groups if vg.name not in bones]
        for n in dropped:
            human.vertex_groups.remove(human.vertex_groups[n])
        if dropped:
            print(f"[mpfb] dropped {len(dropped)} non-bone groups: {sorted(dropped)[:5]}")
        # dropping region masks can leave a vertex with no influence at all, and an
        # unweighted vertex stays at the origin while its neighbours deform - which reads as
        # a huge stretch. Re-normalise and verify after the drop.
        bpy.ops.object.select_all(action='DESELECT')
        human.select_set(True)
        bpy.context.view_layer.objects.active = human
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        after = sum(1 for v in human.data.vertices
                    if any(g.weight > 0.01 for g in v.groups))
        orphans = len(human.data.vertices) - after
        print(f"[mpfb] after dropping non-bone groups: {after}/{len(human.data.vertices)} "
              f"weighted ({orphans} orphans)")
        human.parent = arm
        human.matrix_parent_inverse = arm.matrix_world.inverted()
        mod = human.modifiers.new("Armature", 'ARMATURE')
        mod.object = arm
        print(f"[mpfb] bound to {arm.name}")

        print(f"[mpfb] bound to {arm.name}")

        # Hybrid blend. Measured: the shoulder collapses 91 edges under a 75-degree raise
        # where the reference asset collapses none, and the hip 15 where the reference does 6.
        # Smoothing the authored weights there barely helped (57 -> 55). So take the heat
        # solve's weights inside those joint regions and blend them with the authored ones
        # through a smooth proximity mask, which is the sequence the model recommended.
        import mathutils
        joints = {}
        for b in ("upperarm_L", "upperarm_R", "thigh_L", "thigh_R"):
            bone = arm.data.bones.get(b)
            if bone:
                joints[b] = arm.matrix_world @ bone.head_local
        radius = 0.34

        heat = human.copy()
        heat.data = human.data.copy()
        heat.name = "body_heat_tmp"
        bpy.context.scene.collection.objects.link(heat)
        for vg in list(heat.vertex_groups):
            heat.vertex_groups.remove(vg)
        # Bone-heat refuses this decimated mesh ("failed to find solution"), so the blend
        # source is the distance solver instead - the one that measured 5/6 earlier.
        deform = ["pelvis", "spine_01", "spine_02", "spine_03", "chest", "neck", "head",
                  "clavicle_L", "upperarm_L", "lowerarm_L", "hand_L",
                  "clavicle_R", "upperarm_R", "lowerarm_R", "hand_R",
                  "thigh_L", "shin_L", "foot_L", "toe_L",
                  "thigh_R", "shin_R", "foot_R", "toe_R"]
        segs = {}
        for n in deform:
            b = arm.data.bones.get(n)
            if b:
                segs[n] = (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
        hg = {n: heat.vertex_groups.new(name=n) for n in segs}
        heat_ok = 0
        for v in heat.data.vertices:
            p = heat.matrix_world @ v.co
            ds = []
            for n, (h0, t0) in segs.items():
                ab = t0 - h0
                den = ab.dot(ab)
                tt = 0.0 if den < 1e-9 else max(0.0, min(1.0, (p - h0).dot(ab) / den))
                ds.append(((p - (h0 + ab * tt)).length, n))
            ds.sort()
            near = ds[:2]
            ws = [(1.0 / max(d, 1e-4) ** 2, n) for d, n in near]
            tot = sum(w for w, _ in ws) or 1.0
            for w, n in ws:
                hg[n].add([v.index], w / tot, 'REPLACE')
            heat_ok += 1
        print(f"[mpfb] distance solve for blending: {heat_ok}/{len(heat.data.vertices)} weighted")

        if heat_ok >= len(heat.data.vertices) * 0.5:
            names = {vg.index: vg.name for vg in human.vertex_groups}
            hnames = {vg.index: vg.name for vg in heat.vertex_groups}
            bones = {b.name for b in arm.data.bones}
            blended = 0
            for v in human.data.vertices:
                p = human.matrix_world @ v.co
                m = 0.0
                for c in joints.values():
                    d = (p - c).length
                    if d < radius:
                        # smoothstep falloff so the blend reaches zero at the boundary and
                        # cannot leave a weight discontinuity
                        t = 1.0 - d / radius
                        # bias toward the solver weights in the joint region: the authored
                        # skin holds the deltoid on the clavicle, which collapses under a raise
                        m = max(m, min(1.0, 1.35 * (t * t * (3 - 2 * t))))
                if m <= 0.02:
                    continue
                auth_w = {names[g.group]: g.weight for g in v.groups
                          if names.get(g.group) in bones}
                hv = heat.data.vertices[v.index]
                h = {hnames[g.group]: g.weight for g in hv.groups
                     if hnames.get(g.group) in bones}
                mix = {}
                for k in set(auth_w) | set(h):
                    mix[k] = (1 - m) * auth_w.get(k, 0.0) + m * h.get(k, 0.0)
                top = sorted(mix.items(), key=lambda kv: -kv[1])[:4]
                tot = sum(w for _, w in top) or 1.0
                for k in set(auth_w) | set(h):
                    vg = human.vertex_groups.get(k)
                    if vg:
                        vg.remove([v.index])
                for k, w in top:
                    vg = human.vertex_groups.get(k) or human.vertex_groups.new(name=k)
                    vg.add([v.index], w / tot, 'REPLACE')
                blended += 1
            print(f"[mpfb] blended heat weights into {blended} shoulder/hip vertices")
            bpy.ops.object.select_all(action='DESELECT')
            human.select_set(True)
            bpy.context.view_layer.objects.active = human
            bpy.ops.object.vertex_group_limit_total(limit=4)
            bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        bpy.data.objects.remove(heat, do_unlink=True)

        # Targeted smoothing. Measured: the calibrated stress test fails on collapsed edges
        # at the shoulder (57 vs 4 allowed) and the hip (27 vs 12). Smoothing the authored
        # weights inside those joint regions only - not globally, which pulled leg weight
        # onto the pelvis and made the knees worse - is the first fix to try.
        from mathutils import Vector as _V
        regions = ("upperarm_L", "upperarm_R", "clavicle_L", "clavicle_R",
                   "thigh_L", "thigh_R")
        centres = []
        for b in regions:
            bone = arm.data.bones.get(b)
            if bone:
                centres.append(arm.matrix_world @ bone.head_local)
        radius = 0.20
        sel = [v.index for v in human.data.vertices
               if any(((human.matrix_world @ v.co) - c).length < radius for c in centres)]
        if sel:
            bpy.ops.object.select_all(action='DESELECT')
            human.select_set(True)
            bpy.context.view_layer.objects.active = human
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='DESELECT')
            bpy.ops.object.mode_set(mode='OBJECT')
            for i in sel:
                human.data.vertices[i].select = True
            bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
            human.data.use_paint_mask_vertex = True
            bpy.ops.object.vertex_group_smooth(group_select_mode='ALL', factor=0.5, repeat=3)
            human.data.use_paint_mask_vertex = False
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.vertex_group_limit_total(limit=4)
            bpy.ops.object.vertex_group_normalize_all(lock_active=False)
            print(f"[mpfb] smoothed weights in {len(sel)} joint-region vertices "
                  f"(radius {radius} m)")

    # keep only the body and its armature: MPFB leaves helper meshes (a 2 m cube among them)
    # that inflated every downstream bounding box and the final rescale
    keep = {human.name} | {o.name for o in bpy.context.scene.objects if o.type == 'ARMATURE'}
    for o in list(bpy.context.scene.objects):
        if o.type == 'MESH' and o.name not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    print(f"[mpfb] output objects: {sorted(o.name for o in bpy.context.scene.objects)}")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
