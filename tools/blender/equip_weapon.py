#!/usr/bin/env python3
"""equip_weapon.py — attach a weapon PART to a unit at its hand socket.

The reference method: a unit is a body plus parts, and a weapon is a separate mesh bound
to the hand bone (verified in dow_chaos_chaos_marine.glb, which ships `bolter` and body as
two meshes). This script swaps the weapon part on an assembled unit, which is how wargear
works in the shipped games — a data change, not a re-model.

Usage:
  blender -b --python equip_weapon.py -- --unit unit.glb --weapon weapon.glb \
      --bone hand_R --out out/unit_equipped.glb [--scale 0.5] [--offset 0,0,0]
"""
import bpy, math, os, sys
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "weapon": None, "bone": "hand_R", "out": "/tmp/equipped.glb",
         "scale": 0.5, "offset": "0,0,0", "rot": "0,0,0", "mode": "bone"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    a["scale"] = float(a["scale"])
    a["offset"] = tuple(float(x) for x in str(a["offset"]).split(","))
    a["rot"] = tuple(math.radians(float(x)) for x in str(a["rot"]).split(","))
    return a


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a["unit"]) if a["unit"].endswith(".blend") else None
    if not a["unit"].endswith(".blend"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=a["unit"])

    arm = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE'][0]
    body = [o for o in bpy.context.scene.objects
            if o.type == 'MESH' and 'weapon' not in o.name.lower()][0]

    # drop any existing weapon part: this is a swap. Remember where it sat so the
    # replacement can take its place in a posed body (a body reconstructed holding a
    # rifle has its hands closed around that exact position).
    old_bbox = None
    for o in list(bpy.context.scene.objects):
        if o.type == 'MESH' and 'weapon' in o.name.lower():
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            old_bbox = (mn, mx)
            print(f"[equip] removing existing weapon part {o.name} "
                  f"(was at {tuple(round(v,2) for v in (mn+mx)/2)}, "
                  f"size {tuple(round(v,2) for v in (mx-mn))})")
            bpy.data.objects.remove(o, do_unlink=True)

    if a["bone"] not in arm.data.bones:
        raise SystemExit(f"bone {a['bone']} not on the rig")

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["weapon"])
    incoming_all = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    # a weapon file may also contain a body (the reference GLBs ship both): keep only
    # the mesh that looks like a weapon
    incoming = [o for o in incoming_all
                if any(k in o.name.lower() for k in ("weapon", "bolter", "gun", "rifle", "sword", "blade"))]
    for o in incoming_all:
        if o not in incoming:
            print(f"[equip] ignoring non-weapon mesh {o.name} ({len(o.data.polygons)} faces)")
            bpy.data.objects.remove(o, do_unlink=True)
    if not incoming:
        raise SystemExit("no weapon-like mesh in the weapon file")

    # the weapon arrives in its own space: scale it to a sane size, put it at the hand,
    # then bind 100% to the hand bone
    bpy.ops.object.select_all(action='DESELECT')
    for o in incoming:
        o.select_set(True)
    bpy.context.view_layer.objects.active = incoming[0]
    if len(incoming) > 1:
        bpy.ops.object.join()
    weapon = bpy.context.view_layer.objects.active
    weapon.name = "weapon"

    dims = max(weapon.dimensions)
    s = a["scale"] / max(dims, 1e-6)
    weapon.scale = (s, s, s)
    bpy.context.view_layer.update()

    if a["mode"] == "original" and old_bbox is not None:
        # place the replacement exactly where the fused weapon was
        omn, omx = old_bbox
        target_len = a["scale"]           # real weapon length in metres, not the fragment
        cur = max(weapon.dimensions)
        k = (target_len / max(cur, 1e-6))
        weapon.scale = (k, k, k)
        bpy.context.view_layer.update()
        centre = (omn + omx) / 2
        bpy.ops.object.select_all(action='DESELECT')
        weapon.select_set(True); bpy.context.view_layer.objects.active = weapon
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        from mathutils import Vector as V2
        wmn = V2((1e9,)*3); wmx = V2((-1e9,)*3)
        for v in weapon.data.vertices:
            w = weapon.matrix_world @ v.co
            for i in range(3):
                wmn[i] = min(wmn[i], w[i]); wmx[i] = max(wmx[i], w[i])
        weapon.location += centre - (wmn + wmx) / 2
        bpy.context.view_layer.update()
        hand = centre
        print(f"[equip] placed at the original weapon position {tuple(round(v,2) for v in centre)}")
        hand_bone = None
    else:
        hand_bone = arm.pose.bones[a["bone"]]
    if hand_bone is not None:
        weapon.rotation_mode = 'QUATERNION'
        from mathutils import Euler
        weapon.rotation_quaternion = ((arm.matrix_world @ hand_bone.matrix).to_quaternion()
                                     @ Euler(a["rot"], 'XYZ').to_quaternion())
        bpy.context.view_layer.update()
        # the real hand: centroid of the vertices weighted to this bone
        gi = body.vertex_groups.get(a["bone"])
        pts = []
        if gi is not None:
            for v in body.data.vertices:
                for g in v.groups:
                    if g.group == gi.index and g.weight > 0.12:
                        pts.append(body.matrix_world @ v.co)
                        break
        if pts:
            hand = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"[equip] hand centroid from {len(pts)} weighted verts: "
                  f"{tuple(round(v,2) for v in hand)}")
        else:
            hand = arm.matrix_world @ hand_bone.head
        weapon.location = hand + Vector(a["offset"])
    bpy.context.view_layer.update()

    bpy.ops.object.select_all(action='DESELECT')
    weapon.select_set(True)
    bpy.context.view_layer.objects.active = weapon
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    for vg in list(weapon.vertex_groups):
        weapon.vertex_groups.remove(vg)
    # bind to the hand bone nearest the part, so it follows the arm
    bind_bone = a["bone"]
    if a["mode"] == "original":
        best, bestd = bind_bone, 1e18
        for b in arm.data.bones:
            if "hand" not in b.name.lower() and "weapon" not in b.name.lower():
                continue
            d = ((arm.matrix_world @ b.head_local) - hand).length
            if d < bestd:
                best, bestd = b.name, d
        bind_bone = best
    vg = weapon.vertex_groups.new(name=bind_bone)
    vg.add(range(len(weapon.data.vertices)), 1.0, 'REPLACE')
    print(f"[equip] bound to {bind_bone}")
    m = weapon.modifiers.new("Armature", 'ARMATURE')
    m.object = arm
    weapon.parent = arm

    tris = sum(len(p.vertices) - 2 for p in weapon.data.polygons)
    print(f"[equip] {weapon.name}: {tris} tris, bound to {a['bone']} at {tuple(round(v,2) for v in hand)}")

    # the weapon file may carry its own armature and clips: drop them, this unit keeps
    # its own rig and its own 31 clips
    for o in list(bpy.data.objects):
        if o.type == 'ARMATURE' and o is not arm:
            print(f"[equip] dropping foreign armature {o.name}")
            bpy.data.objects.remove(o, do_unlink=True)
        elif o.type == 'MESH' and o not in (body, weapon):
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
