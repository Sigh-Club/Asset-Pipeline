"""bar_unit_build.py — one-command bar-compliant unit build (Blender 5.1).

Chain: clean 53-joint base human -> fit armour plates -> decimate to the measured
DoW2 budget -> consolidate materials to <= 6 with textures -> author a real action
library on the rig -> export bar_unit.glb. Gate with tools/bar_gate.py.

Run:  blender -b --factory-startup -t 6 --python-exit-code 1 -P tools/blender/bar_unit_build.py -- <out-dir>
"""
import json
import os
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(argv[0] if argv else "output/bar-unit").resolve()
OUT.mkdir(parents=True, exist_ok=False)
REPO = Path(__file__).resolve().parents[2]
BASE = REPO / "output/pilots/line_infantry/v0.1.0/base02/native_oracle.glb"
HELMET = REPO / "output/r8-study-15b/helmet.glb"
CHEST = REPO / "output/trace03-chest/plate.glb"
SHOULDER = REPO / "output/trace03-shoulder/plate.glb"
GEN = REPO / "assets/generated"

# Per-part simplification before the corpus gate. The equipment has its own allocation.
TRIS = {"body": 2060, "helmet": 820, "chest": 550, "shoulder": 395}
HEIGHT = 1.8

sys.path.insert(0, str(Path(__file__).parent))
from bar_stance import ready, LOW_SHOTS, SHOT_FRAMES, lift_weight, cover_offset
from bar_loadout import fittings,atlas,solve,spin,T,lower_body
from bar_turn import turn_body, TURN_FRAMES
import author_clips as ac  # noqa: E402

# author_clips.py pose keys -> our 53-joint rig bone names
BONE_MAP = {
    "spine_01": "spine_01", "spine_02": "spine_02", "chest": "spine_03", "head": "head",
    "pelvis": "pelvis",
    "clavicle_L": "clavicle_l", "clavicle_R": "clavicle_r",
    "upperarm_L": "upperarm_l", "upperarm_R": "upperarm_r",
    "lowerarm_L": "lowerarm_l", "lowerarm_R": "lowerarm_r",
    "thigh_L": "thigh_l", "thigh_R": "thigh_r",
    "shin_L": "calf_l", "shin_R": "calf_r",
    "foot_L": "foot_l", "foot_R": "foot_r",
}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 48


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def load(path):
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(Path(path).resolve()), disable_bone_shape=True)
    bpy.context.view_layer.update()
    return [o for o in scene.objects if o not in before]


def decimate(obj, target):
    tris = tri_count(obj)
    if tris <= target:
        return tris
    weld = obj.modifiers.new("Weld", "WELD")
    weld.merge_threshold = 0.0001
    mod = obj.modifiers.new("Dec", "DECIMATE")
    mod.ratio = target / tris
    mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_move_to_index(modifier=weld.name, index=0)
    bpy.ops.object.modifier_apply(modifier=weld.name)
    bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    # Collapsing tiny closed features can leave coincident opposite faces.
    if obj.data.validate():
        print(f"[repair] validated collapsed faces on {obj.name}")
    if obj.data.validate():raise ValueError(f"Unstable mesh {obj.name}")
    return tri_count(obj)


def material(name, image):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    tree = m.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.65
    return m


def load_image(rel):
    path = GEN / rel / "maps" / "albedo.png"
    if not path.exists():
        raise SystemExit(f"missing material texture {path}")
    im = bpy.data.images.load(str(path.resolve()))
    im.scale(512, 512)
    im.pack()
    return im


# ------------------------------------------------------------------ base body
native = load(BASE)
rig, = [o for o in native if o.type == "ARMATURE"]
body, = [o for o in native if o.type == "MESH"]
rig.animation_data_clear()
for b in rig.pose.bones:
    b.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()
# drop the shipped probe clip so only our action library exports
for a in list(bpy.data.actions):
    bpy.data.actions.remove(a)

# materials
im_uniform = load_image("cloth_underlayer")
import numpy as np
pixels=np.array(im_uniform.pixels[:],dtype=np.float32).reshape(-1,4)
pixels[:,:3]*=(.52,.72,.93)
im_uniform.pixels.foreach_set(pixels.ravel())
im_uniform.update()
im_uniform.pack()
profile=json.loads(Path(os.environ.get("IOA_STANCE_PROFILE", REPO/"configs/pilots/line_stance.json")).read_text())
if profile["lead"] != "l":
    raise ValueError("Current rifle rig requires a left lead")
(OUT/"stance.json").write_text(json.dumps(profile,indent=2)+"\n")
recipe=json.loads((REPO/"configs/plates/verified_field.json").read_text())
rest={b.name:rig.matrix_world@b.bone.matrix_local for b in rig.pose.bones}
mat_uniform = material("uniform", im_uniform)
mat_uniform.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value=.92
body.data.materials.clear()
body.data.materials.append(mat_uniform)
for f in body.data.polygons:
    f.material_index = 0
    f.use_smooth = True
body.name = "body"

print(f"[tri] body {tri_count(body)} -> {decimate(body, TRIS['body'])}")


# ------------------------------------------------------------------ attachments
def attach(path, label, bone, pos, angle, scale, target, turn_x=0.0):
    objects = load(path)
    tr = (Matrix.Translation(pos) @ Matrix.Rotation(math.radians(angle), 4, "Z")
          @ Matrix.Scale(scale, 4))
    if turn_x:
        tr = tr @ Matrix.Rotation(turn_x, 4, "X")
    mesh = None
    for o in objects:
        if o.type != "MESH":
            continue
        m = tr @ o.matrix_world
        o.data.transform(m)
        o.matrix_world = Matrix.Identity(4)
        o.parent = None
        o.name = f"{label}_{label}"
        meshes = [o] if mesh is None else None
        for f in o.data.polygons:
            f.use_smooth = True
        mesh = o
    tris = 0
    for o in objects:
        if o.type != "MESH":
            continue
        # UV required on every primitive
        if not o.data.uv_layers:
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project()
            bpy.ops.object.mode_set(mode="OBJECT")
        tris += decimate(o, target)
        # rigid single-bone bind
        o.vertex_groups.clear()
        vg = o.vertex_groups.new(name=bone)
        vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        o.parent = rig
        o.matrix_parent_inverse = rig.matrix_world.inverted()
        mod = o.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
    pieces.append(mesh)
    print(f"[tri] {label} -> {tris} on {bone}")

pieces=[]
for path,label,index in [(HELMET,'helmet',0),(CHEST,'chest',1),(SHOULDER,'shoulder_l',2),(SHOULDER,'shoulder_r',3)]:
    _,_,bone,pos,angle,scale=recipe['attachments'][index]
    is_arm=label.startswith('shoulder')
    attach(path,label,bone,pos,angle,scale,TRIS['shoulder' if is_arm else label],-.49 if is_arm else 0.)
gear,(hands,fingers)=fittings(rig,body,rest,recipe,decimate)
atlas(pieces+[gear],material,recipe)

# ------------------------------------------------------------------ clips
def remap(pose_map):
    return {BONE_MAP[k]: v for k, v in pose_map.items() if k in BONE_MAP}


def author(name, keys):
    base_pose = {}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    if hasattr(rig.animation_data, "action_slot") and act.slots:
        rig.animation_data.action_slot = act.slots[0]
    for track in rig.animation_data.nla_tracks:track.mute=True
    # Solve at the export cadence. Interpolating rotations between sparse poses
    # lets a constrained hand drift even when the endpoints agree.
    sampled=[]
    for (f0,p0,b0),(f1,p1,b1) in zip(keys,keys[1:]):
        for frame in range(f0,f1):
            u=(frame-f0)/(f1-f0)
            sampled.append((frame,ac.blend(p0,p1,u),b0+(b1-b0)*u))
    for frame, pose_map, bob in sampled+[keys[-1]]:
        scene.frame_set(frame)
        pose = remap(pose_map)
        for pb in rig.pose.bones:
            if pb.name.startswith(('clavicle','upperarm','lowerarm','hand_','index_','middle_','ring_','pinky_','thumb_')):
                if frame==keys[0][0]:pb.matrix_basis=Matrix.Identity(4)
                continue
            pb.rotation_mode = "QUATERNION"
            e = pose.get(pb.name, (0.0, 0.0, 0.0))
            pb.rotation_quaternion = Euler(e, "XYZ").to_quaternion()
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            if pb.name == "pelvis":
                pb.location = (0.0, 0.0, bob)
                pb.keyframe_insert("location", frame=frame)
        bpy.context.view_layer.update()
        def key(n,m):
            pb=rig.pose.bones[n]
            pb.rotation_mode='QUATERNION'
            pb.matrix=rig.matrix_world.inverted()@m
            pb.keyframe_insert('rotation_quaternion',frame=frame)
            bpy.context.view_layer.update()
        low=0.
        if name!='death':
            if name.startswith('turn_'):
                low=turn_body(rig,rest,key,name,frame,keys[-1][0],profile)
            else:
                low=lower_body(rig,rest,key,name,frame,keys[-1][0],bob,profile)
        if name.startswith('death'):
            u=max(0,(frame-6)/(keys[-1][0]-6))
            amount=u*u*(3-2*u)
            P=rest['pelvis']
            side=1. if name.endswith('_l') else (-1. if name.endswith('_r') else 0.)
            key('pelvis',T(P.translation+Vector((0,.64*amount,0)))@spin('Y',side*0.38*amount)@spin('X',-1.62*amount)@P.to_3x3().to_4x4())
        upper=rig.matrix_world@rig.pose.bones['spine_03'].matrix@rest['spine_03'].inverted()
        strength=ready(name,frame)
        recoil=.034 if name=='fire' and frame==2 else 0.
        if name in LOW_SHOTS:recoil=.032*math.exp(-((frame-75)/2.0)**2)
        if name.startswith('cover_high') and name.endswith('fire'):recoil=.025*math.exp(-((frame-9)/1.4)**2)
        lift=.06*math.sin(math.pi*(frame-1)/(keys[-1][0]-1)) if name=='reload' else 0.
        prop=upper@T((.001-.068*strength,-.26+.04*strength+recoil,1.155+.24*strength+lift))@spin('Z',-.39-1.03*strength)@spin('Y',.442*(1-strength))
        if name in ('walk','run'):
            phase=math.tau*(frame-1)/(keys[-1][0]-1)
            lag=math.sin(2*phase-.65)
            prop=upper@T((.001,-.348-.018*lag,1.339+.052*lag))@spin('Z',-.57)@spin('Y',(.003 if name=='run' else .10)-.04*lag)
        if strength:
            pivot=upper@Vector((-.062,-.144+recoil,1.435+lift))
            raised=T(pivot)@spin('Z',-1.51)@spin('Y',.025)
            if name in LOW_SHOTS:raised=raised@spin("Y",-.15)
            if name=='reload':
                d=math.sin(math.pi*(frame-1)/(keys[-1][0]-1))
                raised=raised@spin('X',-.45*d)@spin('Z',.45*d)@T((0.,.015*d,-.025*d))
            if name=='melee':
                raised=raised@T((0.,-.12*strength,.02*strength))@spin('X',.35*strength)
            carry=upper@T((.001,-.26,1.155))@spin('Z',-.39)@spin('Y',.442)
            prop=carry.lerp(raised,strength)
        if name=='idle':
            ph=math.tau*(frame-1)/(keys[-1][0]-1)
            prop=upper@T((.001+.012*math.sin(ph),-.26-.010*math.sin(ph),1.155+.008*math.sin(ph)))@spin('Z',-.39+.05*math.sin(ph))@spin('Y',.442)@spin('X',.06*math.sin(ph))
        if name.startswith('death'):
            a=max(0.,min(1.,(frame-4)/(keys[-1][0]-4)))
            prop=prop@T((0.,-.045*a,-.05*a))
        if low:
            tucked=T((-.035,-.308,.717))@spin('Z',-.005)@spin('Y',.029)
            prop=prop.lerp(tucked,low)
        # Arm solve is reach-limited: if an extreme pose (the death fall) takes a grip
        # past arm length, settle the weapon back toward the neutral carry and retry
        # rather than failing the build.
        safe_prop=prop
        for shrink in (0.,):
            pass
        for side in ('l','r'):
            solved=None
            for candidate in (prop, upper@T((.001,-.26,1.155))@spin('Z',-.39)@spin('Y',.442)):
                try:
                    solved=list(solve(rest,upper,side,hands(side,candidate)))
                    safe_prop=candidate
                    break
                except ValueError:
                    solved=None
            if solved is None:
                raise ValueError(f'{name} frame {frame}: grip out of reach for {side}')
            for n,m in solved:
                key(n,m)
        if name.startswith('death'):
            # Arms go slack and splay during the fall: local rotations on top of the solve.
            amt=max(0.,min(1.,(frame-4)/(keys[-1][0]-4)))
            amt=amt*amt*(3-2*amt)
            for bone,ang in (('upperarm_l',-58.),('upperarm_r',-50.),('lowerarm_l',-36.),
                             ('lowerarm_r',-42.),('hand_l',-22.),('hand_r',-22.)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((math.radians(ang*amt),0,0),'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
            for bone,ang in (('clavicle_l',16.),('clavicle_r',-16.)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((0,0,math.radians(ang*amt)),'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
            # Hands go slack: fingers extend/curl open as the weapon drops.
            for pb in rig.pose.bones:
                if pb.name.startswith(('index','middle','ring','pinky','thumb')):
                    # spread the slack along the chain: proximal joints yield most, the tips
                    # barely move (a single 18 deg bend on every joint inverted finger skin).
                    deg=-22. if '_01_' in pb.name else (-9. if '_02_' in pb.name else -5.)
                    pb.rotation_mode='QUATERNION'
                    pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((math.radians(deg*amt),0,0),'XYZ').to_quaternion()
                    pb.keyframe_insert('rotation_quaternion',frame=frame)
        if name in ('walk','run'):
            # shoulder swing + neck nod give the gait upper-body life the legs alone lack.
            phase=math.tau*(frame-1)/(keys[-1][0]-1)
            sw=math.sin(phase)
            for bone,ang in (('clavicle_l',-12.),('clavicle_r',12.)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((0,0,math.radians(ang*sw)),'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
            pb=rig.pose.bones['neck_01']
            pb.rotation_mode='QUATERNION'
            pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((math.radians(-9+4*math.sin(2*phase)),0,0),'XYZ').to_quaternion()
            pb.keyframe_insert('rotation_quaternion',frame=frame)
        if name in ('death_l','death_r'):
            # Directional falls: the side variant turns head and shoulders further and
            # spreads the arms differently, not just a rolled pelvis.
            sgn=1. if name.endswith('_l') else -1.
            a2=max(0.,min(1.,(frame-6)/(keys[-1][0]-6)))
            a2=a2*a2*(3-2*a2)
            for bone,axis,ang in (('spine_03','Y',10.*sgn),('neck_01','Y',14.*sgn),('head','Y',16.*sgn),
                                  ('upperarm_l','Z',-22.*sgn),('upperarm_r','Z',-22.*sgn),
                                  ('lowerarm_l','X',-14.*sgn),('lowerarm_r','X',-14.*sgn)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                e=[0.,0.,0.]
                e['XYZ'.index(axis)]=math.radians(ang*a2)
                pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler(e,'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
        if name=='melee':
            u=(frame-1)/max(1.,keys[-1][0]-1)
            swing=math.sin(math.pi*u)
            for bone,ang in (('clavicle_l',-14.),('clavicle_r',10.)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((0,0,math.radians(ang*swing)),'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
        if name=='melee':
            u=(frame-1)/max(1.,keys[-1][0]-1)
            swing=math.sin(math.pi*u)
            for pb in rig.pose.bones:
                if '_02_' in pb.name and pb.name.startswith(('index','middle','ring','pinky','thumb')):
                    pb.rotation_mode='QUATERNION'
                    pb.rotation_quaternion=base_pose.get(pb.name,pb.rotation_quaternion)@Euler((math.radians(-13*swing),0,0),'XYZ').to_quaternion()
                    pb.keyframe_insert('rotation_quaternion',frame=frame)
        if name=='reload':
            u=(frame-1)/max(1.,keys[-1][0]-1)
            dip=math.sin(math.pi*u)
            for bone,ang in (('upperarm_l',-28.),('lowerarm_l',-46.),('hand_l',-18.)):
                pb=rig.pose.bones[bone]
                pb.rotation_mode='QUATERNION'
                pb.rotation_quaternion=pb.rotation_quaternion@Euler((math.radians(ang*dip),0,0),'XYZ').to_quaternion()
                pb.keyframe_insert('rotation_quaternion',frame=frame)
        if frame==keys[0][0]:
            for n,m in fingers.items():key(n,prop@m)
        # Offsets below are expressed as `base @ offset`: fingers and clavicles are not
        # re-solved per frame, so reading the live quaternion would accumulate every frame.
        if frame==keys[0][0]:
            base_pose.update({pb.name: pb.rotation_quaternion.copy() for pb in rig.pose.bones
                       if pb.name.startswith(('index','middle','ring','pinky','thumb','clavicle'))})
        if name.startswith('cover_low_'):
            hip=rig.pose.bones['pelvis']
            hip.matrix=rig.matrix_world.inverted()@T(cover_offset(name,frame))@rig.matrix_world@hip.matrix
            hip.keyframe_insert('location',frame=frame)
        if name.startswith('death'):
            bpy.context.view_layer.update()
            dg=bpy.context.evaluated_depsgraph_get()
            bottom=min(min((ev.matrix_world@v.co).z for v in ev.data.vertices)
                       for ev in (part.evaluated_get(dg) for part in [body,gear,*pieces]))
            hip=rig.pose.bones['pelvis']
            hip.matrix=rig.matrix_world.inverted()@T((0,0,-bottom+0.02))@rig.matrix_world@hip.matrix
            hip.keyframe_insert('location',frame=frame)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, act)
    strip.name = name
    if name not in ("walk","run",*LOW_SHOTS):
        strip.scale=2.0  # Preserve the timing of the 24 Hz non-locomotion library.
    track.mute = True
    rig.animation_data.action = None


clips = ac.build_clip_list()
# The death pose lies the body down; damp its pelvis drop so it settles on the floor, not through it.
clips = [(n, [(f, p, b * 0.50 if n.startswith("death") else b) for f, p, b in keys])
         for n, keys in clips]
for name in LOW_SHOTS:
    clips.append((name,[(f,ac.CROUCH,-.30*(1-lift_weight(f))) for f in range(1,SHOT_FRAMES+2)]))
for name, keys in clips:
    if name in ("walk","run"):
        _,keys=ac.cycle(name,41 if name=="walk" else 33)
    author(name, keys)
print(f"[clips] authored {len(clips)} actions")

# Opt in to the engine's authored pivot contract; legacy assets remain unchanged.
rig["ioaMotionProfile"] = "line-pivot-v1"
reach = sum((rest[a].translation - rest[b].translation).length
            for a, b in [("thigh_l", "calf_l"), ("calf_l", "foot_l")])
# Linear support velocity from the authored cycle, not twice the toe's extrema.
rig["ioaNominalGait"] = {"walk": 1.82 * reach / (40 / 48), "run": 2.23 * reach / (32 / 48)}
scene.frame_set(1)
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.file_preview_type="NONE"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bar_unit.blend"))

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    filepath=str(OUT / "bar_unit.glb"), export_format="GLB", use_selection=True,
    export_animations=True, export_skins=True, export_animation_mode="NLA_TRACKS",
    export_normals=True, export_texcoords=True, export_influence_nb=4, export_extras=True,
)
tris = sum(tri_count(o) for o in scene.objects if o.type == "MESH")
print(f"[ok] {OUT / 'bar_unit.glb'} tris={tris} clips={len(clips)}")
