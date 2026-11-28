#!/usr/bin/env python3
"""assemble_unit.py — fit the part library onto a body and bind the kit to the rig.

Facts this script is built on (each one learned by measurement, see docs):

* The glTF armature's bone heads are not in the mesh's transform space, so bone maths is
  not a usable source of positions.
* This body is bound mostly to a `neutral_bone` catch-all and has no foot/shin groups, so
  only some limbs have usable vertex clusters: head, chest, spine, pelvis, upperarm and
  hands do; feet and shins do not.
* A part authored against a nominal figure will not fit an arbitrary body, so each part is
  rescaled to its real-world size at this body's height.

Placement is therefore hybrid: cluster anchor where the body gives one, metric fraction of
body height where it does not. Each part also states which of its own faces attaches
(bottom / top / centre) and how it must be rotated.

  blender -b --python assemble_unit.py -- --body base_body.glb --parts out/parts --out unit.glb
"""
import bpy, json, math, os, sys
from mathutils import Vector, Euler

# part: dict(
#   size   metric size at 1.80 m body (w, d, h)
#   anchor ("cluster", bone) or ("metric", (x, y, z) fractions of body height)
#   face   which face of the part meets the anchor: centre | bottom | top | inner | outer
#   off    fine offset in metres at 1.80 m, added after alignment
#   rot    rotation xyz degrees
# )
PARTS = {
    # offsets are body-relative: (right, forward, up) in metres at 1.80 m
    # cluster centres on this body: head z 0.65, neck 0.57, chest 0.46, spine_02 0.34,
    # pelvis 0.17, thigh 0.13, upperarm (+-0.13, 0.47), hands (+-0.48, 0.20), feet at the
    # bbox floor -0.89. Sizes below are fitted to those, not to a nominal figure.
    "helm": dict(size=(0.25, 0.27, 0.25), anchor=("cluster", "head"),
                 face="centre", off=(0, 0.005, 0.03), rot=(0, 0, 0)),
    "cuirass": dict(size=(0.40, 0.28, 0.38), anchor=("cluster", "chest"),
                    face="centre", off=(0, 0.0, 0.0), rot=(0, 0, 0)),
    "backpack": dict(size=(0.32, 0.18, 0.36), anchor=("cluster", "chest"),
                     face="centre", off=(0, -0.14, 0.02), rot=(0, 0, 0)),
    "belt": dict(size=(0.34, 0.26, 0.11), anchor=("cluster", "pelvis"),
                 face="centre", off=(0, 0.0, 0.03), rot=(0, 0, 0)),
    "servo_ring": dict(size=(0.38, 0.28, 0.09), anchor=("cluster", "pelvis"),
                       face="centre", off=(0, 0.0, 0.10), rot=(0, 0, 0)),
    "pauldron_1": dict(size=(0.20, 0.22, 0.15), anchor=("cluster", "upperarm_L"),
                       face="centre", off=(0.03, 0.0, 0.05), rot=(0, 0, 0)),
    "pauldron_-1": dict(size=(0.20, 0.22, 0.15), anchor=("cluster", "upperarm_R"),
                        face="centre", off=(-0.03, 0.0, 0.05), rot=(0, 0, 0)),
    "boot": dict(size=(0.14, 0.30, 0.17), anchor=("metric", (0.050, -0.02, 0.055)),
                 face="centre", off=(0, 0, 0), rot=(0, 0, 0)),
    "glove": dict(size=(0.13, 0.12, 0.22), anchor=("cluster", "hand_L"),
                  face="centre", off=(0, 0, 0), rot=(0, 0, 0)),
    "knee": dict(size=(0.15, 0.14, 0.15), anchor=("metric", (0.045, -0.02, 0.30)),
                 face="centre", off=(0, 0, 0), rot=(0, 0, 0)),
    # the rifle's long axis is its local Z, so it is laid forward to be held
    "rifle_suppressed": dict(size=(0.08, 0.27, 0.99), anchor=("cluster", "hand_R"),
                             face="centre", off=(0, 0.18, 0.0), rot=(90, 0, 0)),
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"body": None, "parts": None, "out": "/tmp/unit.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def obj_bbox(ob):
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, (lo + hi) * 0.5, (hi - lo)


def cluster(body, bone):
    gi = body.vertex_groups.get(bone)
    if gi is None:
        return None
    pts = []
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == gi.index and g.weight > 0.15:
                pts.append(body.matrix_world @ v.co)
                break
    if len(pts) < 20:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, (lo + hi) * 0.5, (hi - lo)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["body"])
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if not meshes or not arms:
        sys.exit("[assemble] body has no mesh/armature")
    arm, body = arms[0], max(meshes, key=lambda o: len(o.data.vertices))
    arm.data.pose_position = 'REST'
    bpy.context.view_layer.update()

    blo, bhi, bctr, bdim = obj_bbox(body)
    H = bdim.z
    k = H / 1.80
    print(f"[assemble] body {H:.2f} m, factor {k:.3f}, bbox {tuple(round(v,2) for v in blo)}.."
          f"{tuple(round(v,2) for v in bhi)}")

    # which way does this body face? the chest cluster is on the front of the torso, so if
    # it sits below the bbox centre in Y the figure faces -Y.
    ch = cluster(body, "chest")
    fwd = -1.0 if (ch and ch[2].y < bctr.y) else 1.0
    print(f"[assemble] figure faces {'-Y' if fwd < 0 else '+Y'}")

    def world_off(right, forward, up):
        """(right, forward, up) in body terms -> world vector."""
        return Vector((right, forward * fwd, up)) * k

    done, missing = [], []
    MIRROR = {"boot": "boot", "knee": "knee", "glove": "glove"}
    work = []
    for part, spec in PARTS.items():
        work.append((part, spec, 1.0))
        if part in MIRROR:
            work.append((part, spec, -1.0))

    for part, spec, side in work:
        path = os.path.join(a["parts"], f"{part}.glb")
        if not os.path.exists(path):
            missing.append(part); continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
        if not new:
            missing.append(part); continue
        bpy.ops.object.select_all(action='DESELECT')
        for o in new:
            o.select_set(True)
        bpy.context.view_layer.objects.active = new[0]
        if len(new) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        ob.name = part if side > 0 else f"{part}_R"

        plo, phi, pctr, pdim = obj_bbox(ob)
        if any(d < 1e-6 for d in pdim):
            missing.append(f"{part}(degenerate)"); continue
        ob.scale = (spec["size"][0] * k / pdim.x,
                    spec["size"][1] * k / pdim.y,
                    spec["size"][2] * k / pdim.z)
        ob.rotation_mode = 'QUATERNION'
        ob.rotation_quaternion = Euler(
            tuple(math.radians(v) for v in spec["rot"]), 'XYZ').to_quaternion()
        bpy.context.view_layer.update()
        plo, phi, pctr, pdim = obj_bbox(ob)

        kind, ref = spec["anchor"]
        cl = cluster(body, ref) if kind == "cluster" else None
        if cl:
            tgt = cl[2].copy()
        else:
            if kind == "cluster":
                missing.append(f"{part}(no cluster {ref})")
            tgt = Vector((bctr.x + ref[0] * H, bctr.y + ref[1] * H, blo.z + ref[2] * H))
        face = spec["face"]
        if face == "bottom":
            tgt.z = tgt.z + 0.5 * pdim.z
        elif face == "top":
            tgt.z = tgt.z - 0.5 * pdim.z
        elif face == "front":
            tgt.y = tgt.y - 0.5 * pdim.y
        elif face == "inner":
            tgt.x = tgt.x - 0.5 * pdim.x * (1 if tgt.x >= bctr.x else -1)

        tgt += world_off(*spec["off"])
        if side < 0:                       # mirror across the body centre plane
            tgt.x = 2 * bctr.x - tgt.x
        ob.location += tgt - pctr
        bpy.context.view_layer.update()
        _, _, fctr, fdim = obj_bbox(ob)
        print(f"[part] {part:17s} ctr {tuple(round(v,2) for v in fctr)} "
              f"dim {tuple(round(v,2) for v in fdim)}")

        for vg in list(ob.vertex_groups):
            ob.vertex_groups.remove(vg)
        vg = ob.vertex_groups.new(name="neutral_bone")
        vg.add(range(len(ob.data.vertices)), 1.0, 'REPLACE')
        m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm
        done.append(ob.name)

    print(f"[assemble] placed {len(done)}/{len(PARTS)}")
    if missing:
        print(f"[assemble] PROBLEM {missing}")
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons)
               for o in bpy.context.scene.objects if o.type == 'MESH')
    print(f"[assemble] {tris} tris total")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
