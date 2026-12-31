"""Turn-in-place stepping body (root-local).

The engine rotates the root node by the clip's own angle while the clip plays
(`trimmed` to the nearest 45/90/180 bucket, remaining angle handled by the next clip).
This clip is authored in the pre-rotation (root-local) frame, so:

  * the body turns only because the engine turns the root;
  * a planted foot counter-rotates by the root's current yaw, so it stays put in the
    world while the hips turn over it;
  * each foot lifts and re-plants at the new orientation in turn (lead foot first,
    direction side), with a small lift arc and a lean/twist into the turn.

`root(p) = angle * smoothstep(p)` must match the engine's easing of `pose.turn`
(`smoothstep(progress)` in `applyCoverClip`).

Name: turn_{l|r}{45|90|180}; 'l' is a positive yaw (spin('Z', +angle)), matching the
three.js positive rotation.y convention.
"""
import math

from mathutils import Vector

from bar_loadout import T, spin
from bar_stance import plant, stance

TURN_FRAMES = {45: 9, 90: 15, 180: 25}


def turn_angle(name):
    side = name[5]
    degrees = int(name[6:])
    return (1.0 if side == 'l' else -1.0) * math.radians(degrees)


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def turn_body(rig, rest, key, name, frame, last, profile):
    angle = turn_angle(name)
    direction = 1.0 if angle >= 0 else -1.0
    p = (frame - 1) / (last - 1)
    root = angle * smooth(p)
    reach = sum((rest[a].translation - rest[b].translation).length
                for a, b in [('thigh_l', 'calf_l'), ('calf_l', 'foot_l')])
    hip = rest['pelvis'].translation
    pivot = Vector((hip.x, hip.y, 0.0))
    bob = -0.010 * math.sin(math.pi * p)
    # Same planted stance as the standing idle: hip shift from the profile and the
    # idle pelvis yaw (-0.154 like lower_body's non-gait branch), so the clip blends
    # from and to idle without a pose step.
    shift, pitch, twist = stance(profile, name, frame, last, 0.0, reach)
    base = T(shift + Vector((0.0, 0.0, bob)) + hip) @ spin('Z', -0.154) @ T(-hip)
    pelvis = rig.pose.bones['pelvis']
    key('pelvis', base @ rest['pelvis'])
    pelvis.keyframe_insert('location', frame=frame)

    for side, s in [('l', 1.0), ('r', -1.0)]:
        hipn, kneen, anklen = [x + side for x in ('thigh_', 'calf_', 'foot_')]
        start = base @ rest[hipn].translation
        end0, yaw0 = plant(profile, side, reach, rest[anklen].translation)
        lead = (side == 'l') == (direction > 0)
        # A quarter/half turn is two steps (lead, trail); a half-turn is three
        # (lead part, trail, lead finish) so neither planted foot has to reach
        # across a 90-degree body rotation.
        if abs(math.degrees(angle)) >= 180:
            windows = ([(0.05, 0.38, 0.0, 0.5), (0.70, 0.95, 0.5, 1.0)] if lead
                       else [(0.38, 0.70, 0.0, 1.0)])
        else:
            windows = [(0.06, 0.50, 0.0, 1.0)] if lead else [(0.50, 0.94, 0.0, 1.0)]
        w, arc = 0.0, 0.0
        for lo, hi, w0, w1 in windows:
            if p >= hi:
                w = w1
                continue
            if p > lo:
                u = (p - lo) / (hi - lo)
                w = w0 + (w1 - w0) * smooth(u)
                arc = math.sin(math.pi * u)
            break
        world = T(pivot) @ spin('Z', angle * w) @ T(-pivot) @ end0
        world = Vector((world.x, world.y, world.z + 0.075 * reach * arc))
        # back into the root-local frame this clip is authored in
        local = T(pivot) @ spin('Z', -root) @ T(-pivot) @ world
        yaw = yaw0 + angle * w - root

        a = rest[kneen].translation - rest[hipn].translation
        b = rest[anklen].translation - rest[kneen].translation
        delta = local - start
        d = delta.length
        limit = (a.length + b.length) * 0.999
        if d > limit:
            # Keep the solve inside leg length: the planted foot slides a few mm
            # rather than the build failing on a rotated stance that over-reaches.
            local = start + delta * (limit / d)
            delta = local - start
            d = limit
        axis = delta.normalized()
        v = Vector((s * 0.12 + math.sin(yaw), -1.0, 0.0))
        t = (a.length_squared - b.length_squared + d * d) / (2.0 * d)
        bend = start + axis * t + (v - axis.dot(v) * axis).normalized() * math.sqrt(a.length_squared - t * t)
        for bone, src, dst, pt in [(hipn, a, bend - start, start), (kneen, b, local - bend, bend)]:
            key(bone, T(pt) @ src.rotation_difference(dst).to_matrix().to_4x4() @ rest[bone].to_3x3().to_4x4())
        key(anklen, T(local) @ spin('Z', yaw) @ rest[anklen].to_3x3().to_4x4())

    # Torso leans and twists a little into the turn; the head leads it.
    lead = direction * 0.12 * math.sin(math.pi * p)
    pivot_s = rest['spine_01'].translation
    torso = T(base @ pivot_s) @ spin('Z', twist + lead * 0.35) @ spin('X', pitch + 0.03 * math.sin(math.pi * p)) @ T(-pivot_s)
    for bone in ('spine_01', 'spine_02', 'spine_03'):
        key(bone, torso @ rest[bone])
    key('head', T(torso @ rest['head'].translation) @ spin('Z', lead * 1.6) @ rest['head'].to_3x3().to_4x4())
    return 0.0
