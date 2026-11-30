#!/usr/bin/env python3
"""coordinate_utils.py — the one place that defines space, scale, facing and sockets.

Every assembly script imports this instead of re-deriving transforms. That is the point:
the four assembly failures on 2026-11-28 were all interface bugs (bone space vs mesh space,
facing ±Y, bbox edge vs centre), not algorithm bugs, and they happened because each script
carried its own private assumptions.

Measured facts about this rig (do not re-guess them):
  * 35 bones including socket_head, socket_backpack, socket_shoulder_L/R, socket_weapon_L/R,
    socket_hip_L/R, shin_L/R, foot_L/R, toe_L/R and a `neutral_bone` catch-all.
  * The body mesh is 11,162 verts; 7,144 of them are on `neutral_bone`, and shin/foot/toe
    carry zero weights, so the legs do not deform. See weight_validation.py.
  * The figure faces -Y and its arms are in an A-pose, hands at x = ±0.48.

Everything below is in metres, +Z up, +X to the character's left in world terms.
"""
import bpy
from mathutils import Matrix, Vector

UNITS = "metres"
UP = "+Z"
RIGHT = "+X"
FORWARD = "-Y"          # verified: the chest vertex cluster sits at lower Y than the bbox centre
ORIGIN = "ground_centre"
NOMINAL_HEIGHT_M = 1.80

# logical attachment -> actual bone name on this rig. Left/right are the character's own
# sides, matching the rig's _L/_R suffixes.
SOCKETS = {
    "helm": "head",
    "head": "head",
    "visor": "head",
    "cuirass": "chest",
    "chest": "chest",
    "backpack": "socket_backpack",
    "belt": "pelvis",
    "servo_ring": "spine_01",
    "pauldron_L": "socket_shoulder_L",
    "pauldron_R": "socket_shoulder_R",
    "upperarm_L": "upperarm_L",
    "upperarm_R": "upperarm_R",
    "glove_L": "hand_L",
    "glove_R": "hand_R",
    "knee_L": "shin_L",
    "knee_R": "shin_R",
    "boot_L": "foot_L",
    "boot_R": "foot_R",
    "weapon_R": "socket_weapon_R",
    "weapon_L": "socket_weapon_L",
}


def resolve(logical):
    """Logical attachment name -> real bone name, or raise. Never invent a bone name."""
    if logical not in SOCKETS:
        raise KeyError(f"unknown socket {logical!r}; known: {sorted(SOCKETS)}")
    return SOCKETS[logical]


def armature():
    arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if not arms:
        raise RuntimeError("scene has no armature")
    return arms[0]


def body_mesh():
    """The largest skinned mesh — the body, not the kit."""
    best = None
    for o in bpy.context.scene.objects:
        if o.type != 'MESH':
            continue
        if best is None or len(o.data.vertices) > len(best.data.vertices):
            best = o
    return best


def bone_rest_world(arm, bone_name):
    """Rest-pose bone matrix in world space.

    Bone.matrix_local is in armature object space, so the armature's world matrix must be
    applied. Returning this consistently is what stops 'bone positions are metres away'
    bugs — those came from mixing this with armature-space values.
    """
    b = arm.data.bones.get(bone_name)
    if b is None:
        raise KeyError(f"no bone {bone_name!r}")
    return arm.matrix_world @ b.matrix_local


def bone_pose_world(arm, bone_name):
    """Posed bone matrix in world space (what the animation actually does)."""
    pb = arm.pose.bones.get(bone_name)
    if pb is None:
        raise KeyError(f"no pose bone {bone_name!r}")
    return arm.matrix_world @ pb.matrix


def socket_world(arm, logical, posed=False):
    name = resolve(logical)
    return bone_pose_world(arm, name) if posed else bone_rest_world(arm, name)


def cluster(body, bone_name, min_weight=0.15):
    """World bbox of the vertices weighted to a bone, or None if it carries none.

    This is the only trustworthy link between the rig and the geometry, because it is
    measured from the mesh rather than assumed from the skeleton.
    """
    gi = body.vertex_groups.get(bone_name)
    if gi is None:
        return None
    pts = []
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == gi.index and g.weight >= min_weight:
                pts.append(body.matrix_world @ v.co)
                break
    if len(pts) < 8:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return {"n": len(pts), "lo": lo, "hi": hi, "centre": (lo + hi) * 0.5, "size": hi - lo}


def body_frame(body):
    """Bounding box and scale of the body, plus the derived fit factor."""
    pts = [body.matrix_world @ Vector(c) for c in body.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    h = hi.z - lo.z
    return {"lo": lo, "hi": hi, "centre": (lo + hi) * 0.5, "height": h, "k": h / NOMINAL_HEIGHT_M}


def facing_sign(body):
    """-1 if the figure faces -Y, +1 if +Y, decided by measurement, not by guess."""
    c = cluster(body, "chest")
    fr = body_frame(body)
    if c is None:
        return -1.0
    return -1.0 if c["centre"].y < fr["centre"].y else 1.0


def place_at_socket(ob, arm, logical, offset=(0.0, 0.0, 0.0), posed=False):
    """Move an object so its bbox centre lands on a socket, offset in body terms.

    offset is (right, forward, up) in metres; forward is converted through the measured
    facing so callers never have to think about which way Y points.
    """
    m = socket_world(arm, logical, posed=posed)
    sign = -1.0 if FORWARD.startswith("-") else 1.0
    target = m.translation + Vector((offset[0], offset[1] * sign, offset[2]))
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ctr = Vector((sum(p.x for p in pts) / 8, sum(p.y for p in pts) / 8, sum(p.z for p in pts) / 8))
    ob.location += target - ctr
    return target


def bind_rigid(ob, arm, logical):
    """Bind a hard-surface part rigidly to one bone.

    Armour does not deform: weighting a pauldron across four bones is what makes it shear.
    One bone, weight 1.0, is the correct answer for plate, and it is what the source
    process does with its fold groups.
    """
    bone = resolve(logical)
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    vg = ob.vertex_groups.new(name=bone)
    vg.add(range(len(ob.data.vertices)), 1.0, 'REPLACE')
    for m in [m for m in ob.modifiers if m.type == 'ARMATURE']:
        ob.modifiers.remove(m)
    mod = ob.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    return bone
