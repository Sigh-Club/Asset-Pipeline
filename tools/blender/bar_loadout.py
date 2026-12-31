"""Pack unit-specific rigid fittings and markings for the native infantry rig."""
import bpy
import math
import numpy as np
from mathutils import Matrix,Vector
from field_equipment import equip,spin,T
from field_pack import pack

def colour(hexcode):
    return [int(hexcode[i:i+2],16)/255 for i in (1,3,5)]

def fittings(rig,body,rest,recipe,reduce):
    def bind(o,bone,m):
        o.parent=rig
        o.parent_type='BONE'
        o.parent_bone=bone
        o.matrix_parent_inverse=Matrix.Identity(4)
        o.matrix_basis=(rest[bone]@T((0,rig.data.bones[bone].length,0))).inverted()@m
    def mat(name,c,*args):
        material=bpy.data.materials.new('kit_'+name)
        material.diffuse_color=(*colour(c),1)
        return material
    palette=[mat(k,recipe[k]) for k in ('uniform','webbing','binding','guards','hardware')]
    controls=equip(rest,bind,mat,palette,recipe)
    def block(name,bone,p,d,m):
        bpy.ops.mesh.primitive_cube_add(location=p,size=1)
        o=bpy.context.object
        o.name=name
        o.dimensions=d
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        o.data.materials.append(m)
        bind(o,bone,o.matrix_world.copy())
    block('belt','pelvis',(0,-.01,1.034),(.363,.285,.092),palette[1])
    block('buckle','pelvis',(0,-.156,1.035),(.098,.024,.066),palette[4])
    for side,s in [('l',1),('r',-1)]:
        for bone,rows,m in [
            ('foot_',[(.001,-.076,.083,.163),(.029,-.076,.084,.163),(.071,-.073,.083,.157),
                      (.115,-.039,.078,.113),(.158,-.016,.078,.092),(.206,-.015,.077,.088)],palette[2]),
            ('calf_',[(.115,-.015,.075,.084),(.19,-.015,.078,.088),(.28,-.014,.085,.091),
                      (.34,-.016,.087,.104)],palette[2]),
            ('calf_',[(.161,-.015,.081,.091),(.192,-.015,.084,.094)],palette[1])]:
            points=[]; faces=[]
            for j,(z,y,w,d) in enumerate(rows):
                for i in range(12):
                    t=i*math.tau/12
                    x=s*(.206-.112*max(0,z-.074))
                    points.append((x+w*math.cos(t),y+d*math.sin(t),z))
                    u=j*12+i
                    v=j*12+(i+1)%12
                    if j:faces.append((u-12,v-12,v,u))
            faces.extend([tuple(reversed(range(12))),tuple(range(len(points)-12,len(points)))])
            mesh=bpy.data.meshes.new('Boot')
            mesh.from_pydata(points,[],faces)
            mesh.update()
            obj=bpy.data.objects.new('Boot',mesh)
            bpy.context.collection.objects.link(obj)
            mesh.materials.append(m)
            bind(obj,bone+side,Matrix.Identity(4))
        block('webbing','pelvis',(s*.125,-.142,1.027),(.103,.086,.134),palette[1])
        block('flap','pelvis',(s*.125,-.189,1.061),(.105,.021,.05),palette[2])
    for z,r,h,m in [(1.456,.147,.083,palette[3]),(1.507,.121,.048,palette[2]),(1.536,.111,.042,palette[3])]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=16,radius=r,depth=h,location=(0,-.018,z))
        part=bpy.context.object
        part.data.materials.append(m)
        bind(part,'spine_03',part.matrix_world.copy())
    pack(rig,body,recipe)
    gear=bpy.data.objects['Field_equipment']
    reduce(gear,3040)
    return gear,controls

def atlas(pieces,material,recipe):
    # Two projected base-colour sheets with a separate palette strip for rigid surfaces.
    pixels=np.zeros((1024,1024,4),dtype=np.float32)
    pixels[:,:,3]=1.
    atlas=bpy.data.images.new('line02_atlas',1024,1024,alpha=False)
    palette={'plate':'#486078','edge':'#243447','seal':'#111722','amber':'#ffe5a3',
             'steel':'#667281','brass':'#d4af37'}
    slots={}
    copied=set()
    for obj in pieces:
        mesh=obj.data
        uv=mesh.uv_layers.active or mesh.uv_layers.new(name='UVMap')
        for f in mesh.polygons:
            old=mesh.materials[f.material_index]
            name=old.name.split('.')[0]
            if name=='painted_plate':
                offset=0 if obj.name.startswith('chest') else 512
                if offset not in copied:
                    im=next(n.image for n in old.node_tree.nodes if n.type=='TEX_IMAGE')
                    from_image=im.copy()
                    from_image.scale(512,512)
                    pixels[:512,offset:offset+512]=np.array(from_image.pixels[:]).reshape(512,512,4)
                    bpy.data.images.remove(from_image)
                    copied.add(offset)
                for i in f.loop_indices:
                    u,v=uv.data[i].uv
                    uv.data[i].uv=((offset+2+508*u)/1024,(2+508*v)/1024)
            else:
                idx=slots.setdefault(name,len(slots))
                x=(idx%8)*128
                y=512+(idx//8)*128
                rgb=old.diffuse_color[:3] if name.startswith('kit_') else colour(palette[name])
                if idx>=32:raise ValueError('Palette strip overflow')
                if not pixels[y,x,0]:pixels[y:y+128,x:x+128,:3]=rgb
                for i in f.loop_indices:uv.data[i].uv=((x+64)/1024,(y+64)/1024)
            f.material_index=0
        mesh.materials.clear()
    assert len(copied)==2 and 'amber' in slots
    atlas.pixels.foreach_set(pixels.ravel())
    atlas.update()
    atlas.pack()
    shared=material('line_equipment',atlas)
    for obj in pieces:obj.data.materials.append(shared)

def solve(rest,upper,side,hand):
    s=1 if side=='l' else -1
    a,b,c=[k+'_'+side for k in ('upperarm','lowerarm','hand')]
    shoulder=upper@rest[a].translation
    v=rest[b].translation-rest[a].translation
    w=rest[c].translation-rest[b].translation
    ray=hand.translation-shoulder

    d=ray.length
    if not abs(v.length-w.length)<d<v.length+w.length:
        raise ValueError(f'Grip out of reach for {side}, distance {d}')
    axis=ray.normalized()
    p=upper.to_3x3()@Vector((s*.82,.22,-1))
    t=(v.length_squared-w.length_squared+d*d)/(2*d)
    elbow=shoulder+t*axis+(p-axis*p.dot(axis)).normalized()*math.sqrt(v.length_squared-t*t)
    for n,old,new,point in [(a,v,elbow-shoulder,shoulder),(b,w,hand.translation-elbow,elbow)]:
        yield n,T(point)@old.rotation_difference(new).to_matrix().to_4x4()@rest[n].to_3x3().to_4x4()
    yield c,hand


from bar_stance import stance,plant,ready,LOW_SHOTS,pivot_step

def lower_body(rig,rest,key,name,frame,last,bob,profile):
    phase=math.tau*(frame-1)/(last-1)
    gait=name in ('walk','run')
    low=name.startswith(('cover_low','cover_exit','cover_switch','peek_')) or name=='crouch_idle'
    k=min(1.,max(0.,-bob/.30)) if low else 0.
    reach=sum((rest[a].translation-rest[b].translation).length for a,b in [('thigh_l','calf_l'),('calf_l','foot_l')])
    shift,pitch,twist=stance(profile,name,frame,last,k,reach)
    if gait:
        depth=(.152+.042*math.cos(phase*2) if name=='run' else .098-.046*math.cos(phase*2))
        shift=Vector((.032*math.cos(phase),0.,-depth))
    pelvis=rig.pose.bones['pelvis']
    hip=rest['pelvis'].translation
    roll=.055*math.sin(phase) if name=='idle' else 0.
    base=T(shift+hip)@spin('Y',roll)@spin('Z',.165*math.sin(phase) if gait else -.154*(1-k))@T(-hip)
    key('pelvis',base@rest['pelvis'])
    pelvis.keyframe_insert('location',frame=frame)
    for side,s in [('l',1),('r',-1)]:
        hip,knee,ankle=[p+side for p in ('thigh_','calf_','foot_')]
        start=base@rest[hip].translation
        end,yaw=plant(profile,side,reach,rest[ankle].translation)
        if name in LOW_SHOTS:end,yaw=pivot_step(end,yaw,side,name,frame)
        roll=0.
        if gait:
            end=rest[ankle].translation.copy()
            yaw=s*.09
            # Linear support velocity, continuous swing velocity at toe-off and landing.
            run=name=='run'
            support=.375 if run else .5
            u=((frame-1)/(last-1)+support/2+(0 if s==1 else .5))%1
            travel=(2.23 if run else 1.82)*reach
            end.y+=travel*(u-support/2)
            if u>support:
                t=(u-support)/(1-support)
                end.y-=travel*t*t*(3-2*t)
                arc=math.sin(math.pi*t)
                end.z+=arc**2*(.279 if run else .207)*(1+.54*math.cos(math.pi*t))
                roll=(.52 if run else .41)*math.sin(math.tau*t)*arc
                # The heel trails the rising knee, then the toe lifts before landing.
                roll+=(.87 if run else .43)*arc**3
        a=rest[knee].translation-rest[hip].translation
        b=rest[ankle].translation-rest[knee].translation
        delta=end-start
        d=delta.length
        if d>a.length+b.length:raise ValueError(f'Leg target exceeds reach {name} {frame} {side} {d-reach}')
        axis=delta.normalized()
        v=Vector((s*.12+math.sin(yaw),-1.,0))
        t=(a.length_squared-b.length_squared+d*d)/(2*d)
        bend=start+axis*t+(v-axis.dot(v)*axis).normalized()*math.sqrt(a.length_squared-t*t)
        for bone,src,dst,p in [(hip,a,bend-start,start),(knee,b,end-bend,bend)]:
            key(bone,T(p)@src.rotation_difference(dst).to_matrix().to_4x4()@rest[bone].to_3x3().to_4x4())
        key(ankle,T(end)@spin('Z',yaw)@spin('X',roll)@rest[ankle].to_3x3().to_4x4())
        if gait:
            # toe joint flexes at push-off / lands flat: the foot rolls instead of hinging.
            ball='ball_'+side
            toe_roll=roll*.45+ (.10 if name=='run' else .05)*math.sin(math.tau*(u-support))
            key(ball,T(end)@spin('Z',yaw)@spin('X',roll+toe_roll)@rest[ball].to_3x3().to_4x4())
    if low or gait or name in ('idle','aim','fire','reload','cover_high_l_idle','cover_high_r_idle','cover_high_l_fire','cover_high_r_fire'):
        pivot=rest['spine_01'].translation
        lean=((.66 if name=='run' else .50)+.035*math.sin(phase*2)) if gait else pitch
        sign=-1 if '_r' in name else 1
        # Distribute the torso bend across the spine chain + neck so every segment
        # articulates (assigning all bones one world orientation cancelled the local
        # rotations of spine_02/03 — one bone carried the whole torso).
        ztw=-.24*math.sin(phase) if gait else twist
        torso=None
        if low:
            # Cover poses keep the authored single-torso transform (changing their spine
            # distribution moved torso vertices a few mm into the cover face).
            torso=T(base@pivot)@spin('Z',ztw)@spin('X',lean)@T(-pivot)
            for bone in ('spine_01','spine_02','spine_03'):
                key(bone,torso@rest[bone])
        else:
            # Overlap/drag: each spine segment follows the one above it a fraction of a
            # beat later (spine_01 leads, head trails) - simultaneous rotation reads stiff.
            def _lagged(f):
                ff=min(float(last),max(1.,float(f)))
                if gait:
                    ph=math.tau*(ff-1)/(last-1)
                    return (-.115*math.sin(ph),(.58 if name=='run' else .40)+.035*math.sin(2*ph))
                _,p_,t_=stance(profile,name,ff,last,k,reach)
                return (t_,p_)
            for cw,lag,bone in zip((.40,.70,.90,1.0),(0.,.7,1.4,2.0),('spine_01','spine_02','spine_03','neck_01')):
                tw_,ln_=_lagged(frame-lag)
                torso=T(base@pivot)@spin('Z',tw_*cw)@spin('X',ln_*cw)@T(-pivot)
                key(bone,torso@rest[bone])
        scan=.30*(1-math.cos(phase))*.5+.16*math.sin(phase*2) if name=='idle' else (.23*sign*k+.09*math.sin(phase) if low or gait else 0)
        key('head',T(torso@rest['head'].translation)@spin('Z',scan)@spin('X',.06*ready(name,frame)+.22*k)@rest['head'].to_3x3().to_4x4())
    return k
