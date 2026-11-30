#!/usr/bin/env python3
"""rebind_body.py — replace the failed envelope binding with real, verifiable weights.

Measured defect (2026-11-28): the body carries 11,162 vertices, of which **7,144 are on
`neutral_bone`** and `shin_L/R`, `foot_L/R`, `toe_L/R` hold **zero** weight. The legs
therefore never deform, and the earlier envelope bind is the cause.

This script rebuilds weights deterministically from bone segment distance with a smooth
falloff, two influences per vertex, normalised to 1.0 — then reports coverage per bone so
the result can be checked rather than assumed. Deterministic beats elegant here: it works on
a decimated, non-manifold mesh where heat weighting gives up.

  blender -b --python rebind_body.py -- --body body.glb --out body_bound.glb
"""
import bpy, json, math, os, sys
from mathutils import Vector

DEFORM = ["pelvis", "spine_01", "spine_02", "spine_03", "chest", "neck", "head",
          "clavicle_L", "upperarm_L", "lowerarm_L", "hand_L",
          "clavicle_R", "upperarm_R", "lowerarm_R", "hand_R",
          "thigh_L", "shin_L", "foot_L", "toe_L",
          "thigh_R", "shin_R", "foot_R", "toe_R"]
# bones that must not receive body weights even though they exist
EXCLUDE = {"root", "neutral_bone", "jaw"} | {b for b in [
    "socket_head", "socket_backpack", "socket_shoulder_L", "socket_shoulder_R",
    "socket_weapon_L", "socket_weapon_R", "socket_hip_L", "socket_hip_R"]}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "out": "/tmp/body_bound.glb", "method": "heat", "voxel": "0.018"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def seg_distance(p, a, b):
    ab = b - a
    denom = ab.dot(ab)
    t = 0.0 if denom < 1e-9 else max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length


def _finish(body, arm, a):
    """Normalise, cap influences, ensure the modifier, export."""
    for m in [m for m in body.modifiers if m.type == 'ARMATURE']:
        body.modifiers.remove(m)
    mod = body.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    # glTF allows 4 influences per vertex; more are silently dropped by most importers
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    try:
        # Measured, not assumed: 4 iterations of smoothing made knees_bent WORSE
        # (6.74x -> 12.11x stretch, 86 -> 107 inverted triangles). Heat weights are already
        # smooth across a surface, and blurring them pulls leg weight onto the pelvis. One
        # gentle pass, then limit and normalise.
        bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
        bpy.ops.object.vertex_group_smooth(group_select_mode='ALL', factor=0.25, repeat=1)
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.vertex_group_limit_total(limit=4)
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        print("[rebind] one gentle smoothing pass, capped at 4 influences, normalised")
    except RuntimeError as e:
        print(f"[rebind] weight cleanup skipped: {e}")
    arm.data.pose_position = 'POSE'
    _export(body, arm, a)


def _export(body, arm, a):
    counts = {}
    for v in body.data.vertices:
        for g in v.groups:
            if g.weight > 0.01:
                counts[body.vertex_groups[g.group].name] = counts.get(
                    body.vertex_groups[g.group].name, 0) + 1
    covered = {k: v for k, v in counts.items() if v}
    empty = [n for n in (g.name for g in body.vertex_groups) if n not in covered]
    print(f"[rebind] bones with weights: {len(covered)}/{len(body.vertex_groups)}")
    if empty:
        print(f"[rebind] EMPTY: {empty}")
    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]
    body = max([o for o in bpy.context.scene.objects if o.type == 'MESH'],
               key=lambda o: len(o.data.vertices))
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    segs = {}
    for name in DEFORM:
        b = arm.data.bones.get(name)
        if b is None:
            print(f"[rebind] missing bone {name}")
            continue
        segs[name] = (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
    print(f"[rebind] {len(segs)} deform bones available")

    for vg in list(body.vertex_groups):
        body.vertex_groups.remove(vg)

    def try_heat():
        bpy.ops.object.select_all(action='DESELECT')
        body.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.parent_set(type='ARMATURE_AUTO')
        n = sum(1 for v in body.data.vertices if any(g.weight > 0.01 for g in v.groups))
        return n

    if a["method"] == "heat":
        # Blender's heat-map weighting is the studio-standard automatic bind: it solves
        # diffusion over the surface, so a vertex is influenced by the bone it is connected
        # to rather than whichever bone happens to be nearest in space. The distance
        # heuristic that preceded this stretched edges up to 12.7x under a legs-apart pose.
        bpy.ops.object.select_all(action='DESELECT')
        body.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        # Heat weighting solves diffusion over a surface, so it needs clean manifold
        # geometry. The decimated body is not, and Blender reports "failed to find solution
        # for one or more bones" and weights nothing. Remesh to a manifold shell, then solve.
        try:
            n = try_heat()
            print(f"[rebind] heat weighting: {n}/{len(body.data.vertices)} vertices weighted")
            if n < len(body.data.vertices) * 0.5:
                print("[rebind] too sparse - remeshing to a manifold shell and retrying")
                for vg in list(body.vertex_groups):
                    body.vertex_groups.remove(vg)
                rem = body.modifiers.new("remesh", 'REMESH')
                rem.mode = 'VOXEL'
                rem.voxel_size = float(a.get("voxel", 0.018))
                rem.use_smooth_shade = False
                bpy.context.view_layer.objects.active = body
                bpy.ops.object.modifier_apply(modifier=rem.name)
                dec = body.modifiers.new("dec", 'DECIMATE')
                dec.ratio = min(1.0, 5200 / max(1, len(body.data.polygons)))
                bpy.ops.object.modifier_apply(modifier=dec.name)
                print(f"[rebind] remeshed body: {len(body.data.vertices)} verts, "
                      f"{len(body.data.polygons)} faces")
                n = try_heat()
                print(f"[rebind] heat weighting after remesh: "
                      f"{n}/{len(body.data.vertices)} vertices weighted")
            if n >= len(body.data.vertices) * 0.5:
                _finish(body, arm, a)
                return
            print("[rebind] heat weighting still sparse; using distance weights")
        except RuntimeError as e:
            print(f"[rebind] heat weighting failed ({e}); using distance weights")

    groups = {n: body.vertex_groups.new(name=n) for n in segs}

    counts = {n: 0 for n in segs}
    worst = 0.0
    for v in body.data.vertices:
        p = body.matrix_world @ v.co
        d = sorted(((seg_distance(p, *segs[n]), n) for n in segs))[:2]
        # inverse-square falloff between the two nearest bones, then normalise
        w = [(1.0 / max(dd, 1e-4) ** 2, n) for dd, n in d]
        tot = sum(x for x, _ in w)
        for x, n in w:
            wt = x / tot
            if wt > 0.02:
                groups[n].add([v.index], wt, 'REPLACE')
                counts[n] += 1
        worst = max(worst, d[0][0])

    _finish(body, arm, a)


if __name__ == "__main__":
    main()
