#!/usr/bin/env python3
"""build_reference_unit.py — assemble the unit that the concept sheet specifies.

Body + body-derived envelope plates + the free-standing parts the sheet names (helm, block
pauldrons, box backpack). Joint positions come from the GLB inverse bind matrices, not from
bone.matrix_local, because that is offset from the geometry by up to 60 cm in this file.

  blender -b --python build_reference_unit.py -- --body body.glb --plates DIR --parts DIR --out unit.glb
"""
import bpy, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "plates": "/opt/ioa/out/env9", "parts": "/opt/ioa/out/parts_v2",
         "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def load_all(d):
    out = []
    if not os.path.isdir(d):
        return out
    for n in sorted(os.listdir(d)):
        if not n.endswith(".glb"):
            continue
        before = {o.name for o in bpy.context.scene.objects}
        bpy.ops.import_scene.gltf(filepath=os.path.join(d, n))
        for o in bpy.context.scene.objects:
            if o.name not in before and o.type == 'MESH':
                out.append(o)
    return out


def resize(ob, size):
    """Scale a part to a metric size (w, d, h) so a loft authored for another body fits."""
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    dim = Vector((max(p.x for p in pts) - min(p.x for p in pts),
                  max(p.y for p in pts) - min(p.y for p in pts),
                  max(p.z for p in pts) - min(p.z for p in pts)))
    ob.scale = (size[0] / max(dim.x, 1e-6), size[1] / max(dim.y, 1e-6),
                size[2] / max(dim.z, 1e-6))
    bpy.context.view_layer.update()


def seat_bottom(ob, target):
    """Put the part's lowest point on the target, so a helm encloses the head rather than
    floating above it (placing the bbox centre on the joint put it half a helm too high)."""
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) * 0.5
    ob.location += Vector((target.x - ctr.x, target.y - ctr.y, target.z - lo.z))
    bpy.context.view_layer.update()


def place(ob, target, scale=1.0, rot=None):
    ob.scale = (scale, scale, scale)
    if rot:
        ob.rotation_euler = rot
    bpy.context.view_layer.update()
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ctr = sum(pts, Vector()) / 8
    ob.location += target - ctr
    bpy.context.view_layer.update()


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = cu.armature()
    arm.data.pose_position = 'REST'
    body = cu.body_mesh()
    bj = cu.bind_joints(a["body"])
    print(f"[build] bind joints available: {len(bj)}")

    # dark under-suit first: the sheet shows no bare skin anywhere, and a dark filler also
    # hides any gap between plates at zero cost
    suit_path = a.get("suit") or "/opt/ioa/out/shells/undersuit.glb"
    if os.path.exists(suit_path):
        bpy.ops.import_scene.gltf(filepath=suit_path)
        print("[build] under-suit imported")
    else:
        print(f"[build] no under-suit at {suit_path}")

    # body-derived armour, already positioned on the surface
    plates = load_all(a["plates"])
    print(f"[build] {len(plates)} envelope plates imported")

    # free-standing parts the sheet names, placed on measured joints
    parts = load_all(a["parts"])
    by_name = {}
    for ob in parts:
        by_name.setdefault(ob.name.split(".")[0], []).append(ob)
    head = bj.get("head") or bj.get("neck_01")
    if head:
        for ob in by_name.get("helm_v2", []):
            resize(ob, (0.25, 0.27, 0.26))
            seat_bottom(ob, head + Vector((0, 0, 0.10)))
            print(f"[build] helm seated on the head joint "
                  f"{tuple(round(v,2) for v in head)}")
    chest = bj.get("spine_03") or bj.get("chest")
    if chest:
        for ob in by_name.get("backpack_v2", []):
            place(ob, chest + Vector((0, 0.18, 0.02)), scale=1.0)
    for side, jn, dx in (("L", "upperarm_L", 0.06), ("R", "upperarm_R", -0.06)):
        j = bj.get(jn)
        if not j:
            continue
        for ob in by_name.get("pauldron_v2", []):
            # one pauldron file serves both sides: duplicate for the right
            dup = ob
            if side == "R":
                dup = ob.copy(); dup.data = ob.data.copy()
                bpy.context.scene.collection.objects.link(dup)
            resize(dup, (0.20, 0.22, 0.15))
            place(dup, j + Vector((dx, 0, 0.02)), scale=1.0)
            break

    # drop the bare body: the under-suit is a solidified copy of it, so keeping both makes
    # the two surfaces z-fight and the arms and legs render as speckle
    if any(o.name.startswith("undersuit") for o in bpy.context.scene.objects):
        for o in list(bpy.context.scene.objects):
            if o.type == 'MESH' and o.name.startswith("Human"):
                bpy.data.objects.remove(o, do_unlink=True)
        print("[build] bare body removed; the under-suit replaces it")

    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    shift = Vector((-(lo.x + hi.x) * 0.5, -(lo.y + hi.y) * 0.5, -lo.z))
    for o in [arm] + meshes:
        if o.parent is None:
            o.location += shift
    bpy.context.view_layer.update()
    print(f"[build] {len(meshes)} meshes, {tris} tris, height {hi.z - lo.z:.2f} m")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
