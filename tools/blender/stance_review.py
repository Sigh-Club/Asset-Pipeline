"""Render the delivered GLB in a fixed camera and light rig, including posed views."""
import bpy,sys
from pathlib import Path
from mathutils import Vector
src,out=map(Path,sys.argv[-2:])
out.mkdir(exist_ok=False,parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.fps=24
bpy.ops.import_scene.gltf(filepath=str(src.resolve()))
rig,=[o for o in s.objects if o.type=='ARMATURE']
for track in rig.animation_data.nla_tracks:track.mute=True
s.render.engine='CYCLES'
s.cycles.max_bounces=2
s.cycles.use_denoising=True
s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGBA'
s.world=bpy.data.worlds.new('Neutral')
s.world.color=(.42,.46,.54)
for p,w in [((2,-3,4),290),((-2,2,3),380),((-3,-1,2),135)]:
    bpy.ops.object.light_add(type='AREA',location=p)
    o=bpy.context.object
    o.data.energy=w
    o.data.size=2.8
    o.rotation_euler=(Vector((0,0,1))-o.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add()
cam=s.camera=bpy.context.object
cam.data.type='ORTHO'
cam.data.ortho_scale=2.08
s.render.resolution_x=s.render.resolution_y=440
s.cycles.samples=4
s.render.film_transparent=False
bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,-.003))
mat=bpy.data.materials.new('Floor')
mat.use_nodes=True
mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.115,.145,.17,1)
bpy.context.object.data.materials.append(mat)
for name,pos in [] if '--travel' in sys.argv or '--cover-cycle' in sys.argv else [('angle',(-2,-4,1.82)),('side',(-4,0,1.24))]:
    cam.location=pos
    cam.rotation_euler=(Vector((0,-.06,.91))-cam.location).to_track_quat('-Z','Y').to_euler()
    for clip in ['idle','aim','cover_low_l_idle']:
        action=bpy.data.actions[clip]
        rig.animation_data.action=action
        s.frame_set(int(action.frame_range[1]) if clip=='aim' else round(sum(action.frame_range)/2))
        s.render.filepath=str((out/f'{name}-{clip}.png').resolve())
        bpy.ops.render.render(write_still=True)
if '--film' in sys.argv:
    cam.location=(-4,-2,1.65)
    cam.rotation_euler=(Vector((0,-.06,.91))-cam.location).to_track_quat('-Z','Y').to_euler()
    s.cycles.samples=3
    index=0
    for clip in ['idle','aim','fire','cover_low_l_idle','cover_exit_zero']:
        action=bpy.data.actions[clip]
        rig.animation_data.action=action
        start,end=map(int,action.frame_range)
        print('CUT',clip,index,start,end,flush=True)
        for frame in range(start,end+1,2):
            s.frame_set(frame)
            s.render.filepath=str((out/f'frame{index:03}.png').resolve())
            bpy.ops.render.render(write_still=True)
            index+=1
if '--carry' in sys.argv:
    import math
    # Local equivalent of the game's left kneelPose, normal (0,-1).
    bpy.ops.mesh.primitive_cube_add(location=(.64*math.sin(.31),.64*math.cos(.31),.58))
    wall=bpy.context.object
    wall.rotation_euler.z=-.31
    wall.scale=(1.25,.095,.58)
    wall.data.materials.append(mat)
    cam.location=(-4,-1.65,1.42)
    cam.rotation_euler=(Vector((0,0,.9))-cam.location).to_track_quat('-Z','Y').to_euler()
    s.cycles.samples=3
    index=0
    for clip in ['walk','run','cover_low_l_idle','cover_exit_zero']:
        wall.hide_render=not clip.startswith('cover')
        action=bpy.data.actions[clip]
        rig.animation_data.action=action
        start,end=map(int,action.frame_range)
        for frame in range(start,end+1,2):
            s.frame_set(frame)
            s.render.filepath=str((out/f'carry{index:03}.png').resolve())
            bpy.ops.render.render(write_still=True)
            index+=1
if '--travel' in sys.argv:
    import json
    data=json.loads(Path(sys.argv[sys.argv.index('--travel')+1]).read_text())
    cam.location=(-4,-1.55,1.56)
    cam.rotation_euler=(Vector((0,0,.88))-cam.location).to_track_quat('-Z','Y').to_euler()
    s.cycles.samples=3
    marks=[]
    for j in range(-12,13):
        bpy.ops.mesh.primitive_cube_add()
        obj=bpy.context.object
        obj.scale=(1.3,.007,.0004)
        marks.append(obj)
    for clip in ['walk','run']:
        track=data[clip]['track']
        n=len(track)-1
        # Travel implied by the first eighth of the planted ankle trajectory.
        distance=8*(track[0][2]-track[n//8][2])
        action=bpy.data.actions[clip]
        rig.animation_data.action=action
        start,end=map(round,action.frame_range)
        print('Travel',clip,distance,start,end,flush=True)
        for i in range(end-start):
            s.frame_set(start+i)
            for j,obj in enumerate(marks):
                obj.location=(0,distance*((j-12)/4+i/(end-start)),-.002)
            s.render.filepath=str((out/f'{clip}{i:03}.png').resolve())
            bpy.ops.render.render(write_still=True)
if '--cover-cycle' in sys.argv:
    import json
    data=json.loads(Path(sys.argv[sys.argv.index('--cover-cycle')+1]).read_text())
    bpy.ops.object.empty_add(type='PLAIN_AXES')
    root=bpy.context.object
    for o in list(s.objects):
        if o!=root and o.parent is None and o.type in ('ARMATURE','MESH') and o.name!='Plane':
            o.parent=root
    bpy.ops.mesh.primitive_cube_add(location=(0,0,.58))
    wall=bpy.context.object
    wall.scale=(1.25,.095,.58)
    wall.data.materials.append(mat)
    cam.location=(4,-2.1,1.84)
    cam.rotation_euler=(Vector((0,-.57,.91))-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale=2.34
    s.cycles.samples=3
    s.render.resolution_x=s.render.resolution_y=384
    for side in ('left','right'):
        action=bpy.data.actions['cover_low_'+side[0]+'_fire']
        rig.animation_data.action=action
        for i,(yaw,distance) in enumerate(data[side]['frames']):
            if i%2:continue
            s.frame_set(round(action.frame_range[0])+i)
            root.location.y=-distance
            root.rotation_euler.z=yaw
            s.render.filepath=str((out/f'{side}{i//2:03}.png').resolve())
            bpy.ops.render.render(write_still=True)
