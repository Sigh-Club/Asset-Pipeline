"""Native frame stance solver. Linear profile values are fractions of measured leg reach."""
from math import sin,cos,pi,radians
from mathutils import Vector


LOW_SHOTS = ('cover_low_l_fire','cover_low_r_fire')
SHOT_FRAMES = 144
WALL_INSET = .175


def rise(frame):
    # Match coverPresentation.riseWeight across the three-second clip.
    t=min(1.,max(0.,min(frame-25,121-frame)/42))
    return t*t*(3-2*t)


def ready(name,frame):
    if name in LOW_SHOTS:return lift_weight(frame)
    if name in ('fire','reload'):return 1.
    if name=='melee':
        # wind-up to frame 17, then recover (38-frame clip)
        return min(1.,max(0.,(frame-2)/15.)) if frame<=17 else max(0.,1.-(frame-17)/21.)
    if name=='hit':return max(0.,1.-abs(frame-7)/11.)
    if name in ('flinch_a','flinch_b'):return max(0.,1.-abs(frame-3)/8.)
    if name.startswith('cover_high_'):
        return .58+.42*sin(pi*(frame-1)/15)**2 if name.endswith('fire') else .58
    if name!='aim':return 0.
    t=min(1.,(frame-1)/8.)
    return t*t*(3-2*t)


def stance(profile,name,frame,last,low,reach):
    phase=2*pi*(frame-1)/(last-1)
    aim=ready(name,frame)
    side=1 if profile['lead']=='l' else -1
    if name.startswith('peek_'):aim=.65
    def blend(channel):
        neutral=profile['idle'][channel]
        target=profile['aim'][channel]
        return (neutral+(target-neutral)*aim)*(1-low)+profile['cover'][channel]*low
    breathe=(1-cos(phase))*.5 if name=='idle' else 0.
    impulse={2:1.,3:.72,4:.32,5:.08}.get(frame,0) if name=='fire' else (ready(name,frame) if name=='hit' or name.startswith('flinch') else 0.)
    lateral=blend('lateral')+.009*breathe
    if low:lateral+=(-.051 if '_r' in name else .012)*low
    shift=Vector((lateral*side,-blend('forward')+.018*impulse,-blend('sink')+.004*breathe))*reach
    pitch=radians(blend('pitch')-1.4*breathe-2.1*impulse)
    twist=radians(blend('twist'))*side
    if name=='idle':
        # idle holds weight: side-to-side sway through the knees, breathing, small surge.
        shift.x+=.075*sin(phase)*reach
        shift.y-=.045*sin(phase)*reach
        shift.z-=.014*(1-cos(phase*2))*reach
        pitch+=radians(5.5)*breathe
        twist+=radians(13.0)*sin(phase)
    if name=='hit' or name.startswith('flinch'):
        shift.y-=.075*impulse*reach
        shift.z-=.055*impulse*reach
    if name=='melee':
        u=(frame-1)/max(1.,float(last-1))
        swing=sin(pi*u)
        shift.y-=.055*swing*reach
        shift.z-=.030*swing*reach
        twist+=radians(20.0)*swing*side
        pitch+=radians(6.0)*swing
    if name=='reload':
        u=(frame-1)/max(1.,float(last-1))
        dip=sin(pi*u)
        shift.z-=.055*dip*reach
        shift.y+=.045*dip*reach
        pitch+=radians(9.0)*dip
        twist+=radians(10.0)*dip*side
    if low and '_r' in name:twist-=2*radians(profile['cover']['twist'])*low
    if name.startswith('cover_high_'):
        direction=-1 if '_r_' in name else 1
        glance=.5-.5*cos(phase)
        shift.x+=direction*(.018+.037*glance)*reach
        twist+=direction*radians(11)*glance
        pitch+=radians(3)*glance
    return shift,pitch,twist


def plant(profile,side,reach,rest):
    sign=1 if side=='l' else -1
    lead=side==profile['lead']
    end=rest.copy()
    end.x=.5*sign*reach*profile['ankle_width']
    end.y+=(-.5 if lead else .5)*reach*profile['stagger']
    yaw=radians(profile['toe_out_deg'][0 if lead else 1])*sign
    return end,yaw


def pivot_step(end,yaw,side,name,frame):
    """Alternate anchors during the game's normal-facing low-cover turn."""
    from mathutils import Matrix
    turn=rise(frame)
    direction=1 if '_l_' in name else -1
    first=side==('l' if direction==1 else 'r')
    points=[0,.375,1] if first else [0,.625,1]
    spans=[(0,.25),(.5,.75)] if first else [(.25,.5),(.75,1)]
    def anchor(a):
        angle=direction*(.31+(pi-.31)*a)
        return Matrix.Rotation(angle,3,'Z')@end+Vector((0,-.64-.26*a+WALL_INSET*(1-a),0))
    for i,(start,stop) in enumerate(spans):
        if turn<=stop or i==len(spans)-1:
            t=max(0,min(1,(turn-start)/(stop-start)))
            q=t*t*(3-2*t)
            p=anchor(points[i]).lerp(anchor(points[i+1]),q)
            p.z+=.095*sin(pi*t)**2
            angle=direction*(.31+(pi-.31)*turn)
            foot=Matrix.Rotation(-angle,3,'Z')@(p+Vector((0,.64+.26*turn-WALL_INSET*(1-turn),0)))
            return foot,yaw+direction*(pi-.31)*(points[i]+q*(points[i+1]-points[i])-turn)


def lift_weight(frame):
    t=min(1.,max(0.,min(frame-13,133-frame)/42))
    return t*t*(3-2*t)

def cover_offset(name,frame):
    # Move towards the wall in world space during the low hold.
    turn=rise(frame) if name in LOW_SHOTS else 0.
    angle=(1 if '_l_' in name else -1)*(.31+(pi-.31)*turn)
    return Vector((sin(angle),cos(angle),0))*WALL_INSET*(1-turn)
