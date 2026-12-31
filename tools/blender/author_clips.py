#!/usr/bin/env python3
"""author_clips.py — generate the 31-clip contract from a pose library.

Every clip in the asset was a flat identity curve: 360 channels per clip, all constant, so
nothing ever moved while the name-only gate reported success. This authors real motion.

Approach (the one recommended for a CPU-only pipeline with no animator and no mocap):
a small library of key poses as per-bone Euler offsets from rest, plus phase-driven
sinusoids for locomotion, plus short one-shot timelines for the combat clips. Everything is
deterministic and testable, and `motion_check` in glb_contract proves each clip moves.

  blender -b --python author_clips.py -- --unit unit.glb --out unit_anim.glb
"""
import bpy, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

FPS = 24
# degrees: bone -> (x, y, z) euler offsets from the rest pose
D = math.radians


def pose(**kw):
    return {k.replace("__", "_"): tuple(D(v) for v in vals) for k, vals in kw.items()}


# --- pose library ---------------------------------------------------------
RELAX = pose()
AIM = pose(spine_02=(4, 0, 0), chest=(3, 0, 6), head=(-4, 0, -8),
           clavicle_R=(0, 0, -8), upperarm_R=(-58, 10, -18), lowerarm_R=(-52, 0, 0),
           clavicle_L=(0, 0, 6), upperarm_L=(-46, -14, 22), lowerarm_L=(-64, 0, 0),
           thigh_L=(-6, 0, 0), thigh_R=(4, 0, 0))
CROUCH = pose(pelvis=(6, 0, 0), spine_01=(8, 0, 0), spine_02=(6, 0, 0), chest=(4, 0, 0),
              head=(-10, 0, 0), thigh_L=(-52, 0, 4), shin_L=(64, 0, 0), foot_L=(-16, 0, 0),
              thigh_R=(-46, 0, -4), shin_R=(58, 0, 0), foot_R=(-14, 0, 0),
              upperarm_R=(-40, 8, -12), lowerarm_R=(-60, 0, 0),
              upperarm_L=(-34, -10, 14), lowerarm_L=(-58, 0, 0))
# Hit reaction: torso folds back and twists (spine chain 3 bones), head snaps, hips give.
HIT = pose(spine_01=(-20, 6, 10), spine_02=(-16, 5, 12), chest=(-10, 4, 14), neck_01=(8, 0, 0),
           head=(22, 0, -14), thigh_L=(10, 0, 0), thigh_R=(-8, 0, 0))
# Final death pose: torso collapsed and rolled, head thrown, knees folded under the body.
DEATH_END = pose(pelvis=(86, 0, 8), spine_01=(-8, 0, 8), spine_02=(-6, 0, 6), chest=(-4, 0, 8),
                 neck_01=(-8, 0, 0), head=(-16, 0, 18),
                 thigh_L=(-18, 0, 6), shin_L=(26, 0, 0), foot_L=(-8, 0, 0),
                 thigh_R=(-10, 0, -6), shin_R=(14, 0, 0), foot_R=(-6, 0, 0))


def locomotion(phase, swing=28.0, lift=18.0, lean=6.0, arm=22.0, bob=0.02):
    """One walk/run cycle as a function of phase 0..1. Counter-swinging arms, hip bob."""
    s = math.sin(phase * math.tau)
    c = math.cos(phase * math.tau)
    return {
        "pelvis": (D(lean * 0.4), D(5 * s), D(3 * c)),
        "spine_01": (D(lean * 0.3), D(-4 * s), D(2 * c)),
        "spine_02": (D(lean * 0.2), D(-3 * s), D(0)),
        "chest": (D(lean * 0.3), D(-6 * s), D(0)),
        "neck_01": (D(-lean * 0.2), D(2 * s), D(0)),
        "head": (D(-lean * 0.5), D(4 * s), D(0)),
        "thigh_L": (D(swing * s), D(0), D(2)),
        "thigh_R": (D(-swing * s), D(0), D(-2)),
        "shin_L": (D(lift * max(0.0, -s)), D(0), D(0)),
        "shin_R": (D(lift * max(0.0, s)), D(0), D(0)),
        "foot_L": (D(-lift * 0.5 * max(0.0, -s)), D(0), D(0)),
        "foot_R": (D(-lift * 0.5 * max(0.0, s)), D(0), D(0)),
        "upperarm_L": (D(-arm * s), D(0), D(10)),
        "upperarm_R": (D(arm * s), D(0), D(-10)),
        "lowerarm_L": (D(-30 - 12 * max(0.0, s)), D(0), D(0)),
        "lowerarm_R": (D(-30 - 12 * max(0.0, -s)), D(0), D(0)),
    }, bob * c


def blend(a, b, t):
    out = {}
    for k in set(a) | set(b):
        va = a.get(k, (0, 0, 0))
        vb = b.get(k, (0, 0, 0))
        out[k] = tuple(va[i] + (vb[i] - va[i]) * t for i in range(3))
    return out


def cycle(name, frames, **kw):
    """A looping locomotion clip sampled across `frames`."""
    return name, [(f, locomotion((f - 1) / (frames - 1), **kw)[0],
                   locomotion((f - 1) / (frames - 1), **kw)[1]) for f in range(1, frames + 1)]


def oneshot(name, keys):
    """keys: [(frame, pose_dict, pelvis_z)]"""
    return name, keys


def build_clip_list():
    clips = [
        cycle("walk", 25, swing=28, lift=18, lean=6, arm=22, bob=0.018),
        cycle("run", 17, swing=44, lift=30, lean=14, arm=38, bob=0.032),
        oneshot("idle", [(1, RELAX, 0.0), (13, blend(RELAX, AIM, 0.08), 0.010),
                         (25, RELAX, 0.002), (37, blend(RELAX, AIM, 0.04), 0.012),
                         (49, blend(RELAX, AIM, 0.09), 0.010), (61, RELAX, 0.004),
                         (73, RELAX, 0.0)]),
        oneshot("aim", [(1, blend(RELAX, AIM, 0.6), 0.0), (8, AIM, 0.0), (12, AIM, 0.0)]),
        oneshot("fire", [(1, AIM, 0.0), (2, blend(AIM, HIT, 0.22), -0.004),
                         (5, AIM, 0.0), (12, AIM, 0.0)]),
        oneshot("reload", [(1, AIM, 0.0), (10, blend(AIM, CROUCH, 0.35), -0.035),
                           (20, blend(AIM, CROUCH, 0.55), -0.05), (30, blend(AIM, CROUCH, 0.30), -0.028),
                           (40, AIM, 0.0)]),
        # Anticipation: one frame of forward lean before the recoil, then overshoot/settle.
        oneshot("hit", [(1, RELAX, 0.0), (3, blend(HIT, RELAX, -0.12), 0.006), (5, HIT, -0.035),
                        (12, blend(HIT, RELAX, 0.45), -0.02), (20, blend(RELAX, HIT, 0.18), -0.004),
                        (27, RELAX, 0.0)]),
        oneshot("melee", [(1, RELAX, 0.0), (7, blend(RELAX, AIM, 0.55), -0.02),
                          (14, blend(AIM, HIT, 0.55), -0.05), (22, blend(AIM, HIT, 0.25), -0.03),
                          (32, RELAX, 0.0)]),
        oneshot("death", [(1, RELAX, 0.0), (6, blend(RELAX, HIT, 0.85), -0.03),
                          (14, blend(HIT, CROUCH, 0.55), -0.20),
                          (24, blend(HIT, DEATH_END, 0.55), -0.38),
                          (34, DEATH_END, -0.62), (40, DEATH_END, -0.63)]),
        oneshot("death_l", [(1, RELAX, 0.0), (6, blend(RELAX, HIT, 0.85), -0.03),
                            (14, blend(HIT, CROUCH, 0.55), -0.20),
                            (24, blend(HIT, DEATH_END, 0.55), -0.38),
                            (34, DEATH_END, -0.62), (40, DEATH_END, -0.63)]),
        oneshot("death_r", [(1, RELAX, 0.0), (6, blend(RELAX, HIT, 0.85), -0.03),
                            (14, blend(HIT, CROUCH, 0.55), -0.20),
                            (24, blend(HIT, DEATH_END, 0.55), -0.38),
                            (34, DEATH_END, -0.62), (40, DEATH_END, -0.63)]),
        oneshot("crouch_idle", [(1, CROUCH, -0.30), (14, blend(CROUCH, AIM, 0.15), -0.30),
                                (25, CROUCH, -0.30)]),
        oneshot("flinch_a", [(1, RELAX, 0.0), (4, blend(RELAX, HIT, 0.88), -0.028),
                             (11, blend(RELAX, HIT, 0.35), -0.01), (18, RELAX, 0.0)]),
        oneshot("flinch_b", [(1, RELAX, 0.0), (4, blend(RELAX, HIT, 0.7), -0.02),
                             (11, blend(RELAX, HIT, 0.85), -0.028), (20, RELAX, 0.0)]),
        oneshot("panic_start", [(1, RELAX, 0.0), (6, blend(RELAX, HIT, 0.5), -0.01), (12, HIT, -0.012)]),
        oneshot("panic_loop", [(1, HIT, -0.012), (8, blend(HIT, RELAX, 0.4), -0.006),
                               (16, HIT, -0.012)]),
        oneshot("panic_stop", [(1, HIT, -0.012), (10, blend(HIT, RELAX, 0.7), 0.0), (16, RELAX, 0.0)]),
        oneshot("flanked_idle", [(1, blend(RELAX, AIM, 0.2), 0.0), (14, blend(RELAX, AIM, 0.4), 0.0),
                                 (25, blend(RELAX, AIM, 0.2), 0.0)]),
    ]
    # cover set: crouched variants of idle/fire with lean and peek
    for side in ("l", "r"):
        yaw = D(18 if side == "l" else -18)
        lean = {k: (v[0], v[1] + yaw * 0.35, v[2]) for k, v in CROUCH.items()}
        peek = dict(lean)
        peek["head"] = (D(-16), yaw * 1.4, D(0))
        peek["chest"] = (D(6), yaw * 0.9, D(0))
        for name, base in ((f"cover_low_{side}_idle", lean), (f"cover_high_{side}_idle", CROUCH),
                           (f"cover_high_{side}_fire", CROUCH)):
            clips.append(oneshot(name, [(1, base, -0.30), (8, peek, -0.28), (16, base, -0.30)]))
        clips.append(oneshot(f"peek_{side}", [(1, lean, -0.30), (6, peek, -0.28), (12, lean, -0.30)]))
    clips += [
        oneshot("cover_exit_low_stepout", [(1, CROUCH, -0.30), (8, blend(CROUCH, RELAX, 0.5), -0.15),
                                           (16, RELAX, 0.0)]),
        oneshot("cover_exit_ninety", [(1, CROUCH, -0.30), (6, blend(CROUCH, RELAX, 0.4), -0.16),
                                      (14, RELAX, 0.0)]),
        oneshot("cover_exit_ninety_stay", [(1, CROUCH, -0.30), (6, blend(CROUCH, RELAX, 0.25), -0.24),
                                           (14, blend(CROUCH, RELAX, 0.25), -0.24)]),
        oneshot("cover_exit_oneeighty", [(1, CROUCH, -0.30), (10, blend(CROUCH, RELAX, 0.6), -0.12),
                                         (20, RELAX, 0.0)]),
        oneshot("cover_exit_zero", [(1, CROUCH, -0.30), (10, blend(CROUCH, RELAX, 0.8), -0.08),
                                    (18, RELAX, 0.0)]),
        oneshot("cover_switch_hl_hr", [(1, CROUCH, -0.30), (6, blend(CROUCH, HIT, 0.2), -0.26),
                                       (14, CROUCH, -0.30)]),
        oneshot("cover_switch_ll_lr", [(1, CROUCH, -0.30), (6, blend(CROUCH, HIT, 0.15), -0.28),
                                       (14, CROUCH, -0.30)]),
    ]
    # Turn-in-place family: the engine rotates the root while these play; bar_turn.py
    # authors the stepping body in root-local space (see that file's docstring).
    for side in ("l", "r"):
        for deg, frames in ((45, 9), (90, 15), (180, 25)):
            clips.append(oneshot(f"turn_{side}{deg}", [(1, RELAX, 0.0), (frames, RELAX, 0.0)]))
    return clips


def clear_existing(arm):
    if arm.animation_data:
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
        arm.animation_data.action = None
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)


def author(arm, name, keys):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    for frame, pose_map, bob in keys:
        bpy.context.scene.frame_set(frame)
        for pb in arm.pose.bones:
            pb.rotation_mode = 'QUATERNION'
            e = pose_map.get(pb.name, (0.0, 0.0, 0.0))
            pb.rotation_quaternion = __import__("mathutils").Euler(e, 'XYZ').to_quaternion()
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            if pb.name == "pelvis":
                pb.location = (0.0, 0.0, bob)
                pb.keyframe_insert("location", frame=frame)
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, int(keys[0][0]), act)
    strip.name = name
    track.mute = True
    arm.animation_data.action = None
    return act


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    src = argv[argv.index("--unit") + 1] if "--unit" in argv else None
    out = argv[argv.index("--out") + 1] if "--out" in argv else "/tmp/unit_anim.glb"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = cu.armature()
    arm.data.pose_position = 'POSE'
    clear_existing(arm)

    clips = build_clip_list()
    made = []
    for name, keys in clips:
        author(arm, name, keys)
        made.append(name)
    print(f"[clips] authored {len(made)}/{len(clips)}: {sorted(made)[:6]} ...")

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='NLA_TRACKS', use_selection=True)
    print(f"[ok] {out} ({os.path.getsize(out)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
