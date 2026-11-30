#!/usr/bin/env python3
"""assembly_tests.py — the invariants that would have caught all four 2026-11-28 failures.

Every check here corresponds to a real defect that shipped into a render before anyone
noticed. They are cheap, deterministic, and they run against a built GLB or a live scene.

  blender -b --python assembly_tests.py -- unit.glb [--json report.json]

Exit code 0 = all invariants hold, 1 = at least one failed.
"""
import bpy, json, math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

# logical part -> bone it must be bound to, for the bone-follow test
EXPECTED_BINDING = {
    "helm": "head", "cuirass": "chest", "backpack": "socket_backpack",
    "belt": "pelvis", "servo_ring": "spine_01",
    "pauldron_1": "socket_shoulder_L", "pauldron_-1": "socket_shoulder_R",
    "boot": "foot_L", "boot_R": "foot_R", "knee": "shin_L", "knee_R": "shin_R",
    "glove": "hand_L", "glove_R": "hand_R",
    "rifle_suppressed": "socket_weapon_R",
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"src": argv[0] if argv else None, "json": None}
    for i, v in enumerate(argv):
        if v == "--json":
            a["json"] = argv[i + 1]
    return a


def bbox(ob):
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, (lo + hi) * 0.5, (hi - lo)


def evaluated_points(ob):
    """World-space vertices after modifiers — the only way to see armature deformation."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    pts = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return pts


def dominant_bone(ob):
    """The bone holding the most weight on this part."""
    counts = {}
    names = {vg.index: vg.name for vg in ob.vertex_groups}
    for v in ob.data.vertices:
        for g in v.groups:
            if g.weight > 0.5:
                n = names.get(g.group)
                counts[n] = counts.get(n, 0) + 1
    if not counts:
        return None
    return max(counts, key=counts.get)


def main():
    a = args()
    results = []

    def check(name, ok, detail):
        results.append({"check": name, "pass": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    if a["src"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=a["src"])
    arm = cu.armature()
    body = cu.body_mesh()
    frame = cu.body_frame(body)
    # the glTF importer adds an Icosphere as a bone-display helper; it is not in the file
    # and must not be judged as kit
    parts = [o for o in bpy.context.scene.objects
             if o.type == 'MESH' and o is not body and len(o.vertex_groups) > 0]

    # 1. height, against the authoritative 1.80 m in the unit spec
    h = frame["height"]
    check("height", abs(h - cu.NOMINAL_HEIGHT_M) <= 0.036,
          f"{h:.3f} m (target {cu.NOMINAL_HEIGHT_M} ±2%)")

    # 2. facing — measured, so the toe must be on the forward side of the body
    sign = cu.facing_sign(body)
    toe = cu.cluster(body, "toe_L") or cu.cluster(body, "foot_L")
    if toe:
        fwd_ok = (toe["centre"].y - frame["centre"].y) * sign > 0
        check("facing_toe", fwd_ok,
              f"toe y {toe['centre'].y:.3f} vs centre {frame['centre'].y:.3f}, facing {sign:+.0f}")

    # 3. symmetry about the centreline: every off-centre part needs a counterpart at -x
    SINGLE = {"rifle_suppressed"}
    sym_bad = []
    for p in parts:
        if p.name in SINGLE:
            continue
        _, _, c, _ = bbox(p)
        dx = c.x - frame["centre"].x
        if abs(dx) < 0.03:
            continue                      # centre-line part
        if p.name.endswith("_R"):
            continue                      # the mirror is checked from its left twin
        twin = [q for q in parts if q is not p
                and abs((bbox(q)[2].x - frame["centre"].x) + dx) < 0.03
                and abs(bbox(q)[2].z - c.z) < 0.05]
        if not twin:
            sym_bad.append(f"{p.name} at x={dx:+.2f}")
    check("symmetry", not sym_bad, f"unpaired off-centre parts: {sym_bad or 'none'}")

    # 4. every part within tolerance of its socket
    far = []
    for p in parts:
        base = p.name.replace("_R", "").replace("_L", "")
        logical = {"pauldron_1": "pauldron_L", "pauldron_-1": "pauldron_R",
                   "rifle_suppressed": "weapon_R"}.get(base, base)
        if base + "_R" in p.name:
            logical = base + "_R"
        try:
            sock = cu.socket_world(arm, logical)
        except KeyError:
            continue
        _, _, c, dim = bbox(p)
        d = (c - sock.translation).length
        tol = 0.35 + max(dim) * 0.5
        if d > tol:
            far.append(f"{p.name} {d:.2f} m from {cu.resolve(logical)}")
    check("socket_proximity", not far, f"{far or 'all parts within tolerance'}")

    # 5. vertical ordering
    order = ["helm", "pauldron", "cuirass", "belt", "boot"]
    zs = {}
    for key in order:
        for p in parts:
            if p.name.startswith(key):
                zs.setdefault(key, bbox(p)[2].z)
    seq = [zs[k] for k in order if k in zs]
    check("vertical_order", all(seq[i] > seq[i + 1] for i in range(len(seq) - 1)),
          " > ".join(f"{k}:{zs[k]:.2f}" for k in order if k in zs))

    # 6. no part buried inside another's bbox centre
    buried = []
    for i, p in enumerate(parts):
        _, _, c1, d1 = bbox(p)
        for q in parts[i + 1:]:
            _, _, c2, d2 = bbox(q)
            if all(abs(c1[k] - c2[k]) < min(d1[k], d2[k]) * 0.35 for k in range(3)):
                buried.append(f"{p.name}~{q.name}")
    check("no_coincident_centres", not buried, f"{buried or 'none'}")

    # 7. binding: rigid parts must sit on their intended bone, not on neutral_bone
    wrong = []
    for p in parts:
        dom = dominant_bone(p)
        base = p.name.replace("_R", "").replace("_L", "")
        want = EXPECTED_BINDING.get(p.name) or EXPECTED_BINDING.get(base)
        if want and dom != want:
            wrong.append(f"{p.name}->{dom} (want {want})")
        if dom == "neutral_bone":
            wrong.append(f"{p.name} on neutral_bone")
    check("part_binding", not wrong, f"{wrong or 'all parts on intended bones'}")

    # 8. bone-follow: pose each bone and assert its part actually moves
    arm.data.pose_position = 'POSE'
    static = []
    for p in parts:
        dom = dominant_bone(p)
        if not dom or dom == "neutral_bone":
            continue
        pb = arm.pose.bones.get(dom)
        if pb is None:
            continue
        # rotating a bone about its own head does not move a part centred on that head, so
        # measure the furthest vertex from the bone head instead of the bbox centre
        pts = evaluated_points(p)
        far = max(pts, key=lambda q: (q - pb.head).length).copy()
        pb.rotation_mode = 'XYZ'
        old = tuple(pb.rotation_euler)
        pb.rotation_euler = (old[0], old[1] + math.radians(30), old[2])
        bpy.context.view_layer.update()
        pts2 = evaluated_points(p)
        far2 = max(pts2, key=lambda q: (q - pb.head).length)
        moved = (far2 - far).length
        pb.rotation_euler = old
        bpy.context.view_layer.update()
        if moved < 0.01:
            static.append(f"{p.name} ({dom}) moved {moved:.3f} m")
    check("bone_follow", not static, f"{static or 'every bound part follows its bone'}")

    # 9. body weight coverage — the defect that made the legs static
    neutral = 0
    total = len(body.data.vertices)
    gi = body.vertex_groups.get("neutral_bone")
    if gi:
        for v in body.data.vertices:
            if any(g.group == gi.index and g.weight > 0.5 for g in v.groups):
                neutral += 1
    frac = neutral / max(total, 1)
    check("body_neutral_bone", frac < 0.15,
          f"{neutral}/{total} verts ({frac:.0%}) on neutral_bone (limit 15%)")

    # 10. leg coverage — shin/foot must carry weight or the legs never animate
    legless = [b for b in ("shin_L", "shin_R", "foot_L", "foot_R")
               if cu.cluster(body, b) is None]
    check("leg_weights", not legless, f"bones with no weighted geometry: {legless or 'none'}")

    failed = [r for r in results if not r["pass"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} invariants hold")
    if a["json"]:
        with open(a["json"], "w") as fh:
            json.dump(results, fh, indent=2)
        print(f"[report] {a['json']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
